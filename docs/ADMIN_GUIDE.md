# Administrator Guide

This guide provides instructions for system administrators to configure and manage the Survey Workflow Application.

## Table of Contents

1. [Initial Setup](#initial-setup)
2. [User Management](#user-management)
3. [Survey Template Management](#survey-template-management)
4. [Persona Management](#persona-management)
5. [Email Template Configuration](#email-template-configuration)
6. [System Configuration](#system-configuration)
7. [Analytics and Reporting](#analytics-and-reporting)
8. [Troubleshooting](#troubleshooting)

## Initial Setup

### First Login

1. Access the application at your configured URL
2. Login with the admin credentials created during deployment
3. Navigate to Admin section to begin configuration

### Initialize Default Email Templates

```bash
# Via Docker
docker-compose exec backend python -c "
from app.database import SessionLocal
from app.services.email_service import EmailService
db = SessionLocal()
EmailService.create_default_templates(db)
print('Email templates initialized!')
"
```

Or via the UI:
1. Go to Admin > Email Templates
2. Click "Initialize Defaults"

## User Management

### Creating Users

**Via UI:**
1. Navigate to Admin > Users
2. Click "Add User"
3. Fill in:
   - Email
   - Username
   - Full Name
   - Role (Admin, Analyst, Approver, Viewer)
   - Initial Password
4. Click "Create"

**Via API:**
```bash
curl -X POST http://localhost:8000/api/v1/auth/register \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer YOUR_ADMIN_TOKEN" \
  -d '{
    "email": "user@company.com",
    "username": "jdoe",
    "full_name": "John Doe",
    "role": "analyst",
    "password": "SecurePassword123!"
  }'
```

### User Roles Explained

**Admin**
- Full system access
- Manage templates, personas, email templates
- Manage users
- View all surveys and analytics
- Configure system settings

**Analyst**
- Create and complete surveys (Part 1)
- Select approvers
- Save and resume drafts
- View own surveys
- Cannot approve surveys

**Approver**
- Review assigned surveys
- Complete Part 2 (approval section)
- Approve, reject, or request changes
- View surveys assigned for approval
- Cannot initiate surveys

**Viewer**
- Read-only access to completed surveys
- View analytics
- Cannot create or modify surveys

### Managing Existing Users

**Update User:**
1. Navigate to Admin > Users
2. Find user in list
3. Click "Edit"
4. Modify fields as needed
5. Click "Save"

**Deactivate User:**
1. Find user in list
2. Click "Edit"
3. Uncheck "Active"
4. Click "Save"

**Reset Password:**
1. Find user in list
2. Click "Reset Password"
3. Set new temporary password
4. Notify user to change password on next login

## Survey Template Management

### Creating a Survey Template

1. Navigate to Admin > Templates
2. Click "Create Template"
3. Fill in:
   - **Name**: Template name (e.g., "Quarterly Risk Assessment")
   - **Description**: Detailed description
   - **Category**: Grouping category
   - **Instructions**: HTML-formatted instructions shown to respondents
   - **Status**: Draft (for testing) or Active (for use)
   - **Personas**: Select applicable personas
4. Click "Create"

### Adding Questions

**Method 1: Manual Entry**
1. Open the template
2. Click "Add Question"
3. Fill in:
   - **Question Text**: The actual question
   - **Help Text**: Optional guidance
   - **Type**: Select question type
   - **Part**: 1 (for Analyst) or 2 (for Approver)
   - **Section**: Optional grouping
   - **Required**: Yes/No
   - **Options**: For dropdown/radio/checkbox (one per line)
   - **Validation Rules**: Min/max for numbers, regex for text
   - **Persona Tags**: Applicable personas
4. Click "Save"

**Method 2: Excel Import**
1. Open the template
2. Click "Import from Excel"
3. Download template if needed
4. Fill in Excel file:

| Question_ID | Part | Section | Question_Text | Help_Text | Type | Required | Options | Persona_Tags |
|-------------|------|---------|---------------|-----------|------|----------|---------|--------------|
| | 1 | General | What is the project name? | Official name | Text | Yes | | Analyst |
| | 1 | Risk | Risk level? | Select risk | Dropdown | Yes | High\|Medium\|Low | |
| | 2 | Approval | Do you approve? | Final decision | YesNo | Yes | | Manager |

5. Upload file
6. Review import results
7. Fix any errors reported

### Question Types Reference

| Type | Description | When to Use |
|------|-------------|-------------|
| Text | Single-line input | Names, short answers |
| Textarea | Multi-line input | Descriptions, comments |
| Dropdown | Select from list | Single choice from many options |
| Radio | Radio buttons | 3-5 mutually exclusive options |
| Checkbox | Multiple selections | Allow multiple choices |
| Date | Date picker | Dates, deadlines |
| Number | Numeric input | Amounts, counts, percentages |
| YesNo | Yes/No choice | Boolean decisions |

### Template Lifecycle

**Draft → Active → Archived**

- **Draft**: Under development, not available for surveys
- **Active**: Available for creating new surveys
- **Archived**: No longer available, existing surveys unaffected

### Best Practices

1. **Clear Questions**: Make questions unambiguous
2. **Logical Grouping**: Use sections to organize related questions
3. **Help Text**: Provide context for complex questions
4. **Part 1 vs Part 2**:
   - Part 1: Information gathering by analyst
   - Part 2: Review and decision by approver
5. **Required Fields**: Mark essential questions as required
6. **Testing**: Create in Draft status, test thoroughly, then activate

## Persona Management

Personas define respondent profiles for targeted survey experiences.

### Creating a Persona

1. Navigate to Admin > Personas
2. Click "Create Persona"
3. Fill in:
   - **Name**: e.g., "Regulatory Analyst"
   - **Description**: Who this persona represents
   - **Default Instructions**: Custom instructions for this persona
4. Click "Create"

### Assigning Personas to Templates

1. Edit a survey template
2. In "Personas" section, select applicable personas
3. Save template

### Tagging Questions with Personas

When creating questions:
1. In "Persona Tags" field, add relevant personas
2. Questions with persona tags appear when that persona is selected

### Use Cases

- **Regulatory Analyst**: Compliance-focused surveys
- **Branch Manager**: Operational surveys
- **IT Owner**: Technology assessment surveys
- **Finance Lead**: Financial review surveys

## Email Template Configuration

### Viewing Email Templates

1. Navigate to Admin > Email Templates
2. View list of templates by event type:
   - survey_submitted
   - survey_approved
   - survey_rejected
   - survey_needs_changes

### Editing Email Templates

1. Click on template name
2. Edit:
   - **Subject**: Email subject line
   - **Body HTML**: HTML-formatted email body
   - **Body Text**: Plain text version (optional)
3. Use placeholders:
   - `{{ initiator_name }}`
   - `{{ approver_name }}`
   - `{{ survey_name }}`
   - `{{ survey_id }}`
   - `{{ review_link }}`
   - `{{ survey_link }}`
   - `{{ reason }}` (for rejection)
   - `{{ comment }}` (for changes)
4. Click "Save Draft"

### Approving Email Templates

Email templates must be approved before use:

1. Review template carefully
2. Send test email (optional)
3. Click "Approve"
4. Only approved templates are sent

### Example Email Template

**Subject:**
```
[Action Required] Survey ready for review - {{ survey_name }}
```

**Body HTML:**
```html
<html>
<body>
  <h2>Survey Review Required</h2>
  <p>Hello {{ approver_name }},</p>
  <p>A survey has been submitted for your review:</p>
  <ul>
    <li><strong>Survey:</strong> {{ survey_name }}</li>
    <li><strong>Submitted by:</strong> {{ initiator_name }}</li>
  </ul>
  <p>
    <a href="{{ review_link }}" style="background-color: #4CAF50; color: white; padding: 10px 20px; text-decoration: none;">
      Review Survey
    </a>
  </p>
  <p>Thank you,<br>Survey Workflow System</p>
</body>
</html>
```

## System Configuration

### Configuring Email Settings

1. Access server environment
2. Edit `.env` file:
```env
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=your-email@company.com
SMTP_PASSWORD=your-app-password
SMTP_FROM_EMAIL=noreply@company.com
SMTP_FROM_NAME="Survey Workflow System"
```
3. Restart backend service
4. Test by submitting a survey

### Configuring Reminder Settings

In `.env`:
```env
REMINDER_DAYS_UNDER_REVIEW=7  # Days before reminder for pending reviews
REMINDER_DAYS_DRAFT=14         # Days before reminder for incomplete drafts
```

### AI Integration (Future)

Placeholder for AI configuration:
```env
AI_API_ENDPOINT=https://your-ai-service.com/api
AI_API_KEY=your-api-key
```

## Analytics and Reporting

### Dashboard Overview

1. Navigate to Analytics
2. View key metrics:
   - Total surveys
   - Completion rate
   - Average time to complete
   - Overdue surveys

### Filtering Data

Use filters to analyze specific periods or templates:
- Date range
- Template
- Status
- User

### Exporting Data

1. Navigate to desired view
2. Click "Export"
3. Choose format (CSV/Excel)
4. Download file

### Common Reports

**Completion Report:**
- Shows completion rates by template
- Identifies bottlenecks
- Trends over time

**User Activity Report:**
- Most active initiators
- Most active approvers
- Response times

**Overdue Report:**
- Surveys pending beyond threshold
- Helps prioritize follow-ups

## Troubleshooting

### Users Cannot Login

**Check:**
1. User is active (Admin > Users)
2. Correct username/password
3. No account lockout (if implemented)
4. Backend service is running

**Solution:**
- Reset user password
- Activate account if deactivated
- Check backend logs

### Emails Not Sending

**Check:**
1. SMTP configuration in `.env`
2. Email templates are approved
3. Network allows outbound SMTP
4. Email service credentials valid

**Test:**
```bash
# Send test email
docker-compose exec backend python -c "
from app.services.email_service import EmailService
import asyncio
asyncio.run(EmailService.send_email(
    'test@company.com',
    'Test Subject',
    '<p>Test Body</p>',
    'Test Body'
))
"
```

### Survey Submission Fails

**Check:**
1. All required questions answered
2. Approver is assigned
3. User has permission
4. Database connection

**Review:**
- Browser console for errors
- Backend logs
- Database connectivity

### Excel Import Errors

**Common Issues:**
1. **Missing columns**: Add required columns
2. **Invalid question type**: Use supported types
3. **Invalid part number**: Use 1 or 2
4. **Invalid required value**: Use Yes or No

**Solution:**
- Download fresh template
- Review error messages
- Fix and re-upload

### Performance Issues

**If application is slow:**

1. **Check database:**
```bash
# Database size
docker exec survey_postgres psql -U survey_user -d survey_db -c "SELECT pg_size_pretty(pg_database_size('survey_db'));"

# Run vacuum
docker exec survey_postgres psql -U survey_user -d survey_db -c "VACUUM ANALYZE;"
```

2. **Check resource usage:**
```bash
docker stats
```

3. **Review logs for errors:**
```bash
docker-compose logs --tail=100
```

4. **Scale workers** (in production):
   - Increase backend workers in systemd service
   - Add more backend containers

## Maintenance Tasks

### Daily
- Monitor overdue surveys
- Review error logs

### Weekly
- Check system health
- Review analytics
- Backup verification

### Monthly
- User account audit
- Template usage review
- Email template effectiveness
- Database maintenance

### Quarterly
- Security audit
- Performance review
- User training sessions
- Feature requests review

## Best Practices

### Security
1. Use strong passwords
2. Regular password rotation
3. Review user access quarterly
4. Keep system updated
5. Monitor audit logs

### Data Management
1. Regular database backups
2. Archive old surveys
3. Clean up draft surveys
4. Export important data

### User Support
1. Maintain user documentation
2. Provide training for new users
3. Regular feedback collection
4. Quick response to issues

## Getting Help

For administrator support:
- Review logs first
- Check this guide
- Consult API documentation
- Contact technical support with:
  - Error messages
  - Steps to reproduce
  - Log excerpts
  - System configuration

## Appendix

### Useful Commands

```bash
# View all users
docker-compose exec backend python -c "
from app.database import SessionLocal
from app.models.user import User
db = SessionLocal()
users = db.query(User).all()
for u in users:
    print(f'{u.username} - {u.email} - {u.role.value} - Active: {u.is_active}')
"

# View survey statistics
docker-compose exec backend python -c "
from app.database import SessionLocal
from app.models.survey import SurveyInstance
from sqlalchemy import func
db = SessionLocal()
stats = db.query(
    SurveyInstance.status,
    func.count(SurveyInstance.id)
).group_by(SurveyInstance.status).all()
for status, count in stats:
    print(f'{status.value}: {count}')
"

# Database backup
docker exec survey_postgres pg_dump -U survey_user survey_db > backup_$(date +%Y%m%d).sql
```

### Database Schema

See ERD diagram in `docs/schema.png` (if available)

Key tables:
- `users` - User accounts
- `survey_templates` - Survey definitions
- `questions` - Survey questions
- `survey_instances` - Actual surveys
- `responses` - Survey answers
- `personas` - Respondent profiles
- `email_templates` - Email configurations
- `audit_logs` - Activity tracking
