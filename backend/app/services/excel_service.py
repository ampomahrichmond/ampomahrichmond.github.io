"""
Excel import service for loading questions from Excel files
"""
from sqlalchemy.orm import Session
from typing import List, Dict, Any
import pandas as pd
from io import BytesIO
from fastapi import UploadFile, HTTPException, status

from ..models.survey import SurveyTemplate, Question, QuestionType
from ..schemas.survey import ExcelImportResult


class ExcelService:
    """Service class for Excel import operations"""

    REQUIRED_COLUMNS = [
        "Question_Text",
        "Type",
        "Part",
        "Required"
    ]

    OPTIONAL_COLUMNS = [
        "Question_ID",
        "Template_Name",
        "Template_ID",
        "Section",
        "Help_Text",
        "Options",
        "Persona_Tags"
    ]

    @staticmethod
    async def import_questions_from_excel(
        db: Session,
        file: UploadFile,
        template_id: int
    ) -> ExcelImportResult:
        """
        Import questions from an Excel file

        Expected Excel format:
        - Sheet name: "Questions"
        - Columns: Question_ID, Template_Name, Template_ID, Part, Section,
                   Question_Text, Help_Text, Type, Required, Options, Persona_Tags
        """
        try:
            # Verify template exists
            template = db.query(SurveyTemplate).filter(
                SurveyTemplate.id == template_id
            ).first()
            if not template:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Template not found"
                )

            # Read Excel file
            contents = await file.read()
            df = pd.read_excel(BytesIO(contents), sheet_name="Questions")

            # Validate required columns
            missing_columns = [col for col in ExcelService.REQUIRED_COLUMNS if col not in df.columns]
            if missing_columns:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Missing required columns: {', '.join(missing_columns)}"
                )

            # Process each row
            created_count = 0
            updated_count = 0
            errors = []

            for index, row in df.iterrows():
                try:
                    # Validate question type
                    question_type_str = str(row["Type"]).strip().lower()
                    question_type = ExcelService._parse_question_type(question_type_str)
                    if not question_type:
                        errors.append({
                            "row": index + 2,  # +2 for header and 0-indexing
                            "error": f"Invalid question type: {row['Type']}"
                        })
                        continue

                    # Parse required field
                    required = ExcelService._parse_boolean(row.get("Required", "No"))

                    # Parse options for choice-based questions
                    options = None
                    if question_type in [QuestionType.DROPDOWN, QuestionType.RADIO, QuestionType.CHECKBOX]:
                        if pd.notna(row.get("Options")):
                            options = [opt.strip() for opt in str(row["Options"]).split("|")]

                    # Parse persona tags
                    persona_tags = None
                    if pd.notna(row.get("Persona_Tags")):
                        persona_tags = [tag.strip() for tag in str(row["Persona_Tags"]).split(",")]

                    # Check if question exists (update) or new (create)
                    question_id = row.get("Question_ID")
                    if pd.notna(question_id) and question_id:
                        # Update existing question
                        existing_question = db.query(Question).filter(
                            Question.id == int(question_id)
                        ).first()
                        if existing_question:
                            existing_question.question_text = row["Question_Text"]
                            existing_question.help_text = row.get("Help_Text") if pd.notna(row.get("Help_Text")) else None
                            existing_question.question_type = question_type
                            existing_question.part = int(row["Part"])
                            existing_question.section = row.get("Section") if pd.notna(row.get("Section")) else None
                            existing_question.required = required
                            existing_question.options = options
                            existing_question.persona_tags = persona_tags
                            updated_count += 1
                        else:
                            errors.append({
                                "row": index + 2,
                                "error": f"Question ID {question_id} not found"
                            })
                            continue
                    else:
                        # Create new question
                        new_question = Question(
                            template_id=template_id,
                            question_text=row["Question_Text"],
                            help_text=row.get("Help_Text") if pd.notna(row.get("Help_Text")) else None,
                            question_type=question_type,
                            part=int(row["Part"]),
                            section=row.get("Section") if pd.notna(row.get("Section")) else None,
                            required=required,
                            options=options,
                            persona_tags=persona_tags,
                            order=index  # Use row index as default order
                        )
                        db.add(new_question)
                        created_count += 1

                except Exception as e:
                    errors.append({
                        "row": index + 2,
                        "error": str(e)
                    })

            # Commit all changes
            db.commit()

            return ExcelImportResult(
                success=len(errors) == 0,
                created_count=created_count,
                updated_count=updated_count,
                errors=errors,
                message=f"Successfully imported {created_count} new questions and updated {updated_count} questions. {len(errors)} errors encountered."
            )

        except HTTPException:
            raise
        except Exception as e:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Error processing Excel file: {str(e)}"
            )

    @staticmethod
    def _parse_question_type(type_str: str) -> QuestionType:
        """Parse question type from string"""
        type_mapping = {
            "text": QuestionType.TEXT,
            "textarea": QuestionType.TEXTAREA,
            "dropdown": QuestionType.DROPDOWN,
            "radio": QuestionType.RADIO,
            "checkbox": QuestionType.CHECKBOX,
            "date": QuestionType.DATE,
            "number": QuestionType.NUMBER,
            "yesno": QuestionType.YESNO,
            "yes/no": QuestionType.YESNO,
        }
        return type_mapping.get(type_str)

    @staticmethod
    def _parse_boolean(value: Any) -> bool:
        """Parse boolean value from various formats"""
        if isinstance(value, bool):
            return value
        if isinstance(value, str):
            return value.strip().lower() in ["yes", "true", "1", "y"]
        return bool(value)

    @staticmethod
    def generate_excel_template() -> BytesIO:
        """Generate an Excel template file for question import"""
        data = {
            "Question_ID": ["", ""],
            "Template_Name": ["Example Template", "Example Template"],
            "Part": [1, 2],
            "Section": ["General Information", "Approval Section"],
            "Question_Text": [
                "What is the project name?",
                "Do you approve this submission?"
            ],
            "Help_Text": [
                "Enter the official project name",
                "Review all information before approving"
            ],
            "Type": ["Text", "YesNo"],
            "Required": ["Yes", "Yes"],
            "Options": ["", ""],
            "Persona_Tags": ["Analyst,Manager", "Manager,Approver"]
        }

        df = pd.DataFrame(data)
        output = BytesIO()
        with pd.ExcelWriter(output, engine='openpyxl') as writer:
            df.to_excel(writer, sheet_name='Questions', index=False)
        output.seek(0)
        return output
