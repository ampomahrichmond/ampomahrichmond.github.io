"""Live Trading Dashboard - Rich terminal UI for monitoring the engine."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from rich.console import Console
from rich.layout import Layout
from rich.live import Live
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from options_engine.core.models import Position, PortfolioSnapshot, PositionStatus


class TradingDashboard:
    """
    Real-time terminal dashboard for monitoring the trading engine.

    Displays:
    - Portfolio summary
    - Open positions with P&L
    - Scanner results
    - Risk status
    - Recent trades
    - Engine status
    """

    def __init__(self):
        self.console = Console()
        self._live: Optional[Live] = None
        self._engine_status: str = "INITIALIZING"
        self._last_scan_time: Optional[datetime] = None
        self._scanner_results: list[dict] = []
        self._risk_summary: dict = {}
        self._trade_stats: dict = {}
        self._stop_summaries: list[dict] = []

    def start(self, refresh_rate: int = 5) -> Live:
        """Start the live dashboard."""
        self._live = Live(
            self._build_layout(),
            console=self.console,
            refresh_per_second=1 / refresh_rate,
            screen=True,
        )
        return self._live

    def update(
        self,
        portfolio: Optional[PortfolioSnapshot] = None,
        positions: Optional[list[Position]] = None,
        scanner_results: Optional[list[dict]] = None,
        risk_summary: Optional[dict] = None,
        trade_stats: Optional[dict] = None,
        stop_summaries: Optional[list[dict]] = None,
        engine_status: Optional[str] = None,
    ) -> None:
        """Update dashboard with new data."""
        if engine_status:
            self._engine_status = engine_status
        if scanner_results is not None:
            self._scanner_results = scanner_results
            self._last_scan_time = datetime.now()
        if risk_summary:
            self._risk_summary = risk_summary
        if trade_stats:
            self._trade_stats = trade_stats
        if stop_summaries is not None:
            self._stop_summaries = stop_summaries

        if self._live:
            self._live.update(
                self._build_layout(portfolio, positions)
            )

    def _build_layout(
        self,
        portfolio: Optional[PortfolioSnapshot] = None,
        positions: Optional[list[Position]] = None,
    ) -> Layout:
        """Build the complete dashboard layout."""
        layout = Layout()

        layout.split_column(
            Layout(name="header", size=3),
            Layout(name="body"),
            Layout(name="footer", size=3),
        )

        layout["body"].split_row(
            Layout(name="left", ratio=2),
            Layout(name="right", ratio=1),
        )

        layout["left"].split_column(
            Layout(name="portfolio", size=8),
            Layout(name="positions"),
        )

        layout["right"].split_column(
            Layout(name="scanner", ratio=1),
            Layout(name="risk", ratio=1),
            Layout(name="stats", ratio=1),
        )

        # Header
        layout["header"].update(self._build_header())

        # Portfolio
        layout["portfolio"].update(self._build_portfolio_panel(portfolio))

        # Positions
        layout["positions"].update(self._build_positions_panel(positions))

        # Scanner
        layout["scanner"].update(self._build_scanner_panel())

        # Risk
        layout["risk"].update(self._build_risk_panel())

        # Stats
        layout["stats"].update(self._build_stats_panel())

        # Footer
        layout["footer"].update(self._build_footer())

        return layout

    def _build_header(self) -> Panel:
        header = Table.grid(expand=True)
        header.add_column(justify="left", ratio=1)
        header.add_column(justify="center", ratio=1)
        header.add_column(justify="right", ratio=1)

        status_color = "green" if self._engine_status == "RUNNING" else "yellow"
        header.add_row(
            Text("OPTIONS ALPHA ENGINE", style="bold cyan"),
            Text(f"[{self._engine_status}]", style=f"bold {status_color}"),
            Text(datetime.now().strftime("%Y-%m-%d %H:%M:%S"), style="dim"),
        )
        return Panel(header, style="bright_blue")

    def _build_portfolio_panel(self, portfolio: Optional[PortfolioSnapshot]) -> Panel:
        table = Table(show_header=False, expand=True, box=None)
        table.add_column("Metric", style="cyan", width=20)
        table.add_column("Value", justify="right")

        if portfolio:
            pnl_style = "green" if portfolio.unrealized_pnl >= 0 else "red"
            table.add_row("Equity", f"${portfolio.equity:,.2f}")
            table.add_row("Cash", f"${portfolio.cash:,.2f}")
            table.add_row("Buying Power", f"${portfolio.buying_power:,.2f}")
            table.add_row("Positions", str(portfolio.open_positions))
            table.add_row("Market Value", f"${portfolio.total_market_value:,.2f}")
            table.add_row(
                "Unrealized P&L",
                Text(f"${portfolio.unrealized_pnl:,.2f}", style=pnl_style),
            )
        else:
            table.add_row("Status", "Waiting for data...")

        return Panel(table, title="Portfolio", border_style="green")

    def _build_positions_panel(self, positions: Optional[list[Position]]) -> Panel:
        table = Table(expand=True)
        table.add_column("Symbol", style="cyan", width=12)
        table.add_column("Type", width=4)
        table.add_column("Strike", justify="right", width=8)
        table.add_column("Exp", width=10)
        table.add_column("Qty", justify="right", width=4)
        table.add_column("Entry", justify="right", width=8)
        table.add_column("Current", justify="right", width=8)
        table.add_column("P&L", justify="right", width=10)
        table.add_column("P&L%", justify="right", width=8)
        table.add_column("Stop", justify="right", width=8)
        table.add_column("DTE", justify="right", width=4)

        if positions:
            for pos in positions:
                if pos.status != PositionStatus.OPEN:
                    continue
                pnl = pos.unrealized_pnl
                pnl_pct = pos.unrealized_pnl_pct
                pnl_style = "green" if pnl >= 0 else "red"

                table.add_row(
                    pos.underlying,
                    pos.option_type.value.upper(),
                    f"${pos.strike:.0f}",
                    pos.expiration.strftime("%m/%d"),
                    str(pos.quantity),
                    f"${pos.entry_price:.2f}",
                    f"${pos.current_price:.2f}",
                    Text(f"${pnl:,.0f}", style=pnl_style),
                    Text(f"{pnl_pct:.1f}%", style=pnl_style),
                    f"${pos.stop_price:.2f}",
                    str(pos.dte),
                )
        else:
            table.add_row(*["--"] * 11)

        return Panel(table, title="Open Positions", border_style="yellow")

    def _build_scanner_panel(self) -> Panel:
        table = Table(expand=True, show_header=True)
        table.add_column("Symbol", style="cyan", width=8)
        table.add_column("Change%", justify="right", width=8)
        table.add_column("Price", justify="right", width=8)

        for item in self._scanner_results[:10]:
            change = item.get("change", 0)
            style = "green" if change >= 0 else "red"
            table.add_row(
                item.get("symbol", ""),
                Text(f"+{change:.1f}%", style=style),
                f"${item.get('price', 0):.2f}",
            )

        title = "Top Gainers"
        if self._last_scan_time:
            title += f" ({self._last_scan_time.strftime('%H:%M')})"

        return Panel(table, title=title, border_style="cyan")

    def _build_risk_panel(self) -> Panel:
        table = Table(show_header=False, expand=True, box=None)
        table.add_column("Metric", style="cyan", width=18)
        table.add_column("Value", justify="right")

        rs = self._risk_summary
        if rs:
            halted = rs.get("halted", False)
            table.add_row(
                "Status",
                Text("HALTED" if halted else "OK", style="red" if halted else "green"),
            )
            daily = rs.get("daily_pnl_pct", 0)
            table.add_row(
                "Daily P&L",
                Text(
                    f"{daily:+.2f}%",
                    style="green" if daily >= 0 else "red",
                ),
            )
            dd = rs.get("drawdown_pct", 0)
            table.add_row(
                "Drawdown",
                Text(f"{dd:.2f}%", style="red" if dd > 5 else "yellow" if dd > 2 else "green"),
            )
            cb = rs.get("circuit_breaker_active", False)
            table.add_row(
                "Circuit Breaker",
                Text("ACTIVE" if cb else "OFF", style="red" if cb else "dim"),
            )

        return Panel(table, title="Risk Monitor", border_style="red")

    def _build_stats_panel(self) -> Panel:
        table = Table(show_header=False, expand=True, box=None)
        table.add_column("Metric", style="cyan", width=18)
        table.add_column("Value", justify="right")

        stats = self._trade_stats
        if stats:
            table.add_row("Total Trades", str(stats.get("total_trades", 0)))
            wr = stats.get("win_rate", 0)
            table.add_row(
                "Win Rate",
                Text(f"{wr:.1f}%", style="green" if wr > 50 else "red"),
            )
            pf = stats.get("profit_factor", 0)
            table.add_row(
                "Profit Factor",
                Text(f"{pf:.2f}", style="green" if pf > 1 else "red"),
            )
            total = stats.get("total_pnl", 0)
            table.add_row(
                "Total P&L",
                Text(f"${total:,.2f}", style="green" if total >= 0 else "red"),
            )
        else:
            table.add_row("Status", "No trades yet")

        return Panel(table, title="Performance", border_style="magenta")

    def _build_footer(self) -> Panel:
        footer = Table.grid(expand=True)
        footer.add_column(justify="center")
        footer.add_row(
            Text(
                "[Q]uit  [P]ause  [R]esume  [S]can Now  [C]lose All",
                style="dim",
            )
        )
        return Panel(footer, style="dim")

    def print_summary(
        self,
        portfolio: Optional[PortfolioSnapshot] = None,
        positions: Optional[list[Position]] = None,
        trade_stats: Optional[dict] = None,
    ) -> None:
        """Print a static summary (non-live mode)."""
        self.console.print()
        self.console.rule("[bold cyan]OPTIONS ALPHA ENGINE - SUMMARY[/]")
        self.console.print()

        if portfolio:
            self.console.print(f"  Equity:       ${portfolio.equity:,.2f}")
            self.console.print(f"  Cash:         ${portfolio.cash:,.2f}")
            self.console.print(f"  Positions:    {portfolio.open_positions}")
            pnl_color = "green" if portfolio.unrealized_pnl >= 0 else "red"
            self.console.print(
                f"  Unrealized:   [{pnl_color}]${portfolio.unrealized_pnl:,.2f}[/]"
            )

        if trade_stats:
            self.console.print()
            self.console.print(f"  Trades:       {trade_stats.get('total_trades', 0)}")
            self.console.print(f"  Win Rate:     {trade_stats.get('win_rate', 0):.1f}%")
            self.console.print(f"  Total P&L:    ${trade_stats.get('total_pnl', 0):,.2f}")

        self.console.print()
