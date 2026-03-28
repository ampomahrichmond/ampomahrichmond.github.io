"""CLI Interface for the Options Trading Engine."""

from __future__ import annotations

import asyncio
import sys

import click
from rich.console import Console

from options_engine.core.config import AppConfig, Credentials
from options_engine.core.engine import TradingEngine
from options_engine.monitoring.logger import setup_logging

console = Console()


@click.group()
@click.version_option(version="1.0.0", prog_name="Options Trading Engine")
def main():
    """Options Alpha Engine - Industrial-Grade Options Trading Bot."""
    pass


@main.command()
@click.option(
    "--config",
    "-c",
    default="config/default_config.yaml",
    help="Path to configuration file",
)
@click.option(
    "--mode",
    "-m",
    type=click.Choice(["paper", "live"]),
    default=None,
    help="Override trading mode",
)
@click.option(
    "--log-level",
    "-l",
    type=click.Choice(["DEBUG", "INFO", "WARNING", "ERROR"]),
    default=None,
    help="Override log level",
)
@click.option(
    "--no-dashboard",
    is_flag=True,
    default=False,
    help="Disable live dashboard",
)
def run(config: str, mode: str | None, log_level: str | None, no_dashboard: bool):
    """Start the trading engine."""
    # Load configuration
    app_config = AppConfig.load(config)
    credentials = Credentials()

    # Apply overrides
    if mode:
        app_config.engine.mode = mode
    if log_level:
        app_config.monitoring.log_level = log_level

    # Setup logging
    setup_logging(
        log_level=app_config.monitoring.log_level,
        log_file=app_config.monitoring.log_file,
    )

    # Validate credentials
    if not credentials.alpaca_api_key or not credentials.alpaca_secret_key:
        console.print("[bold red]ERROR:[/] Alpaca API credentials not configured!")
        console.print("Set ALPACA_API_KEY and ALPACA_SECRET_KEY environment variables")
        console.print("or create a .env file (see .env.example)")
        sys.exit(1)

    # Safety confirmation for live mode
    if app_config.is_live():
        console.print("[bold red]WARNING: LIVE TRADING MODE[/]")
        console.print("This will execute REAL trades with REAL money.")
        if not click.confirm("Are you sure you want to continue?"):
            sys.exit(0)

    # Display startup info
    console.print()
    console.rule("[bold cyan]OPTIONS ALPHA ENGINE[/]")
    console.print()
    console.print(f"  Mode:       [bold]{app_config.engine.mode.upper()}[/]")
    console.print(f"  Strategy:   {app_config.strategy.name}")
    console.print(f"  Options:    {app_config.strategy.options.type.upper()}")
    console.print(f"  Top N:      {app_config.scanner.top_n_select}")
    console.print(f"  Scan Int:   {app_config.scanner.scan_interval_minutes}min")
    console.print(f"  Trail Stop: {app_config.trailing_stop.trail_pct}%")
    console.print(f"  Max Pos:    {app_config.risk.max_open_positions}")
    console.print(f"  Max Daily:  -{app_config.risk.max_daily_loss_pct}%")
    console.print()

    # Create and start engine
    engine = TradingEngine(app_config, credentials)

    try:
        asyncio.run(engine.start())
    except KeyboardInterrupt:
        console.print("\n[yellow]Shutting down...[/]")


@main.command()
@click.option("--config", "-c", default="config/default_config.yaml")
def scan(config: str):
    """Run a single market scan (no trading)."""
    app_config = AppConfig.load(config)
    credentials = Credentials()

    setup_logging(log_level="INFO")

    if not credentials.alpaca_api_key:
        console.print("[bold red]ERROR:[/] Alpaca credentials not configured!")
        sys.exit(1)

    from options_engine.api.alpaca_client import AlpacaClient
    from options_engine.core.scanner import MarketScanner

    client = AlpacaClient(app_config, credentials)
    client.initialize()
    scanner = MarketScanner(app_config, client)

    console.print("[cyan]Running market scan...[/]")
    results = asyncio.run(scanner.scan())

    if not results:
        console.print("[yellow]No candidates found[/]")
        return

    from rich.table import Table

    table = Table(title="Top Gainers (Options Available)")
    table.add_column("Rank", style="dim", width=4)
    table.add_column("Symbol", style="cyan bold", width=8)
    table.add_column("Price", justify="right", width=10)
    table.add_column("Change %", justify="right", width=10)
    table.add_column("Volume", justify="right", width=12)

    for i, snap in enumerate(results, 1):
        table.add_row(
            str(i),
            snap.symbol,
            f"${snap.price:.2f}",
            f"+{snap.daily_change_pct:.2f}%",
            f"{snap.volume:,}",
        )

    console.print(table)


@main.command()
@click.option("--config", "-c", default="config/default_config.yaml")
@click.argument("symbol")
def chain(config: str, symbol: str):
    """View options chain for a symbol."""
    app_config = AppConfig.load(config)
    credentials = Credentials()

    if not credentials.alpaca_api_key:
        console.print("[bold red]ERROR:[/] Alpaca credentials not configured!")
        sys.exit(1)

    from options_engine.api.alpaca_client import AlpacaClient
    from options_engine.core.options_analyzer import OptionsAnalyzer

    client = AlpacaClient(app_config, credentials)
    client.initialize()
    analyzer = OptionsAnalyzer(app_config, client)

    summary = analyzer.get_chain_summary(symbol.upper())

    if not summary.get("has_options"):
        console.print(f"[yellow]No options found for {symbol}[/]")
        return

    console.print(f"\n[cyan bold]Options Chain: {symbol.upper()}[/]")
    console.print(f"  Total contracts: {summary['contracts']}")
    console.print(f"  Puts: {summary['puts']}  |  Calls: {summary['calls']}")
    console.print(f"  Expirations: {', '.join(summary.get('expirations', []))}")
    if summary.get("strike_range"):
        console.print(
            f"  Strikes: ${summary['strike_range'][0]:.0f} - ${summary['strike_range'][1]:.0f}"
        )


@main.command()
@click.option("--config", "-c", default="config/default_config.yaml")
def status(config: str):
    """Show account and portfolio status."""
    app_config = AppConfig.load(config)
    credentials = Credentials()

    if not credentials.alpaca_api_key:
        console.print("[bold red]ERROR:[/] Alpaca credentials not configured!")
        sys.exit(1)

    from options_engine.api.alpaca_client import AlpacaClient

    client = AlpacaClient(app_config, credentials)
    client.initialize()

    account = client.get_account()
    clock = client.get_market_clock()

    console.print()
    console.rule("[bold cyan]Account Status[/]")
    console.print(f"  Status:       {account['status']}")
    console.print(f"  Equity:       ${account['equity']:,.2f}")
    console.print(f"  Cash:         ${account['cash']:,.2f}")
    console.print(f"  Buying Power: ${account['buying_power']:,.2f}")
    console.print()
    market_status = "[green]OPEN[/]" if clock["is_open"] else "[red]CLOSED[/]"
    console.print(f"  Market:       {market_status}")
    console.print()


@main.command()
def validate():
    """Validate configuration and environment."""
    console.print("[cyan]Validating configuration...[/]")

    # Check config file
    try:
        config = AppConfig.load()
        console.print("  [green]Config file:[/] OK")
    except Exception as e:
        console.print(f"  [red]Config file:[/] {e}")
        return

    # Check credentials
    creds = Credentials()
    if creds.alpaca_api_key and creds.alpaca_secret_key:
        console.print("  [green]API credentials:[/] Set")
    else:
        console.print("  [red]API credentials:[/] Missing")
        console.print("    Set ALPACA_API_KEY and ALPACA_SECRET_KEY")

    # Validate config values
    issues = []
    if config.scanner.top_n_select > 20:
        issues.append("scanner.top_n_select > 20 may cause rate limiting")
    if config.risk.max_daily_loss_pct > 10:
        issues.append("risk.max_daily_loss_pct > 10% is aggressive")
    if config.trailing_stop.initial_stop_pct > 50:
        issues.append("trailing_stop.initial_stop_pct > 50% is very wide")

    if issues:
        console.print("  [yellow]Warnings:[/]")
        for issue in issues:
            console.print(f"    - {issue}")
    else:
        console.print("  [green]Config values:[/] OK")

    console.print()
    console.print("[green]Validation complete.[/]")


if __name__ == "__main__":
    main()
