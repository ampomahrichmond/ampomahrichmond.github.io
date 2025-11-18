# Survey Workflow Application

A comprehensive Python-based survey workflow application with approval flow, similar to Qualtrics, built for enterprise use.

## Features

- **Two-Step Workflow**: Survey completion by Analyst/Associate, followed by review & approval by Business Asset Owner/Leader
- **Customizable Questionnaires**: Support for multiple question types with Excel-based bulk import
- **Role-Based Access Control**: Admin, Analyst, Approver, and Viewer roles
- **Save and Resume**: Respondents can save partially completed surveys and resume later
- **Email Notifications**: Automated workflow notifications for submissions, approvals, and rejections
- **Analytics Dashboard**: Comprehensive statistics on completion rates, pending surveys, and trends
- **Persona-Based Configuration**: Define respondent profiles for targeted survey experiences
- **Audit Logging**: Complete audit trail of all survey actions and status changes
- **AI Integration Ready**: Stubbed endpoints for future AI-powered features

## Technology Stack

### Backend
- **FastAPI**: Modern, fast Python web framework
- **PostgreSQL**: Robust relational database
- **SQLAlchemy**: ORM for database operations
- **Alembic**: Database migrations
- **JWT**: Secure authentication
- **Pydantic**: Data validation
- **aiosmtplib**: Async email sending
- **openpyxl/pandas**: Excel file processing

### Frontend
- **React 18**: Modern UI library
- **Material-UI (MUI)**: Professional component library
- **React Router**: Client-side routing
- **Axios**: HTTP client
- **Recharts**: Data visualization

### Infrastructure
- **Docker & Docker Compose**: Containerization and orchestration
- **Nginx** (optional): Reverse proxy for production

## Project Structure

```
.
├── backend/
│   ├── app/
│   │   ├── api/v1/          # API endpoints
│   │   ├── core/            # Security and utilities
│   │   ├── models/          # Database models
│   │   ├── schemas/         # Pydantic schemas
│   │   ├── services/        # Business logic
│   │   ├── config.py        # Configuration
│   │   ├── database.py      # Database setup
│   │   └── main.py          # FastAPI app
│   ├── requirements.txt
│   ├── Dockerfile
│   └── .env.example
├── frontend/
│   ├── src/
│   │   ├── components/      # Reusable components
│   │   ├── pages/           # Page components
│   │   ├── contexts/        # React contexts
│   │   ├── services/        # API services
│   │   └── utils/           # Utilities
│   ├── package.json
│   └── Dockerfile
├── docs/                    # Documentation
├── docker-compose.yml
└── README.md
```

## Quick Start

### Prerequisites

- Docker and Docker Compose
- Git

### Installation

1. **Clone the repository**
   ```bash
   git clone <repository-url>
   cd survey-workflow-app
   ```

2. **Configure environment**
   ```bash
   cd backend
   cp .env.example .env
   # Edit .env with your configurations
   ```

3. **Start the application**
   ```bash
   docker-compose up -d
   ```

4. **Access the application**
   - Frontend: http://localhost:3000
   - Backend API: http://localhost:8000
   - API Documentation: http://localhost:8000/docs

5. **Create initial admin user**
   ```bash
   docker-compose exec backend python -c "
   from app.database import SessionLocal
   from app.services.user_service import UserService
   from app.schemas.user import UserCreate
   from app.models.user import Role

   db = SessionLocal()
   admin_data = UserCreate(
       email='admin@example.com',
       username='admin',
       full_name='System Administrator',
       password='admin123',
       role=Role.ADMIN
   )
   UserService.create_user(db, admin_data)
   print('Admin user created!')
   "
   ```

## User Roles

### Admin
- Manage survey templates and questions
- Manage personas and email templates
- View global analytics
- Manage users
- Configure system settings

### Analyst/Associate
- Start and complete surveys (Part 1)
- Select approvers
- Save and resume drafts
- View own survey history

### Business Asset Owner/Approver
- Review and approve surveys (Part 2)
- Approve, reject, or request changes
- View assigned surveys

### Viewer
- View completed surveys
- Access analytics reports
- No editing capabilities

## Core Workflows

### 1. Starting a New Survey

1. Analyst logs in
2. Clicks "Start New Survey"
3. Selects:
   - Survey template
   - Persona (optional)
   - Business Asset Owner (approver)
4. Completes Part 1 questions
5. Submits for review
6. System notifies approver via email

### 2. Review and Approval

1. Approver receives email notification
2. Logs in and navigates to "My Approvals"
3. Reviews Part 1 responses (read-only)
4. Completes Part 2 (review questions)
5. Takes action:
   - **Approve**: Survey marked as complete
   - **Reject**: Survey rejected with reason
   - **Request Changes**: Sent back to analyst

### 3. Save and Resume

- Users can save drafts at any time
- Access drafts from "My Surveys"
- Progress indicator shows completion percentage

## Question Types Supported

- **Text**: Single-line text input
- **Textarea**: Multi-line text input
- **Dropdown**: Select from options
- **Radio**: Single choice from options
- **Checkbox**: Multiple selections
- **Date**: Date picker
- **Number**: Numeric input with validation
- **Yes/No**: Boolean choice

## Excel Import

Admins can bulk import questions via Excel files.

### Excel Template Format

| Column | Description | Required |
|--------|-------------|----------|
| Question_ID | Existing ID for updates | No |
| Part | 1 or 2 | Yes |
| Section | Group name | No |
| Question_Text | The question | Yes |
| Help_Text | Helper text | No |
| Type | Question type | Yes |
| Required | Yes/No | Yes |
| Options | Pipe-separated (option1\|option2) | For choice types |
| Persona_Tags | Comma-separated tags | No |

### Download Template

Navigate to Admin > Templates > Import Questions > Download Template

## API Documentation

Full API documentation is available at http://localhost:8000/docs when the backend is running.

### Key Endpoints

#### Authentication
- `POST /api/v1/auth/register` - Register new user
- `POST /api/v1/auth/login` - Login

#### Surveys
- `GET /api/v1/surveys/templates` - List templates
- `POST /api/v1/surveys/instances` - Create survey instance
- `POST /api/v1/surveys/responses` - Save response
- `POST /api/v1/surveys/instances/{id}/submit` - Submit for review
- `POST /api/v1/surveys/instances/{id}/approve` - Approve survey

#### Analytics
- `GET /api/v1/analytics/dashboard` - Dashboard statistics
- `GET /api/v1/analytics/status-breakdown` - Status breakdown
- `GET /api/v1/analytics/timeline` - Timeline data

## Email Notifications

The system sends automated emails for:

1. **Survey Submitted**: Notifies approver when survey is ready for review
2. **Survey Approved**: Notifies analyst when survey is approved
3. **Survey Rejected**: Notifies analyst with rejection reason
4. **Needs Changes**: Notifies analyst with requested changes

### Email Configuration

Configure SMTP settings in `.env`:

```env
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=your-email@gmail.com
SMTP_PASSWORD=your-app-password
SMTP_FROM_EMAIL=noreply@yourcompany.com
SMTP_FROM_NAME="Survey Workflow System"
```

## Analytics

The analytics dashboard provides:

- **Completion Statistics**: Total, completed, rejected, in-progress
- **Completion Rate**: Percentage of approved surveys
- **Average Time**: Time from creation to approval
- **Overdue Surveys**: Surveys pending review beyond threshold
- **Template Usage**: Most used templates
- **User Activity**: Top initiators and approvers
- **Timeline**: Survey creation trends

## Development

### Backend Development

```bash
cd backend
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

### Frontend Development

```bash
cd frontend
npm install
npm start
```

### Running Tests

```bash
# Backend
cd backend
pytest

# Frontend
cd frontend
npm test
```

## Deployment

See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) for production deployment instructions.

## Security

- JWT-based authentication
- Password hashing with bcrypt
- Role-based access control
- SQL injection protection via ORM
- CORS configuration
- Input validation with Pydantic

## Contributing

1. Fork the repository
2. Create a feature branch
3. Commit your changes
4. Push to the branch
5. Create a Pull Request

## License

[Your License Here]

## Support

For issues and questions:
- Open an issue on GitHub
- Contact: [Your Contact Info]

## Roadmap

### Phase 2 Features
- [ ] AI-powered question suggestions
- [ ] AI-generated survey summaries
- [ ] Advanced conditional logic
- [ ] Multi-language support
- [ ] Mobile app
- [ ] Advanced reporting with PDF export
- [ ] Integration with external systems (SSO, Slack, Teams)

## Acknowledgments

Built with modern Python and React technologies for enterprise survey management.
