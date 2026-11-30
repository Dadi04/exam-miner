from enum import StrEnum

class ProblemStatus(StrEnum):
    EXTRACTED = "extracted"
    CLASSIFIED = "classified"
    NEEDS_CLASSIFICATION_REVIEW = "needs_classification_review"
    CLASSIFICATION_APPROVED = "classification_approved"
    SOLVED = "solved"
    NEEDS_SOLUTION_REVIEW = "needs_solution_review"
    SOLUTION_APPROVED = "solution_approved"

class DataSource(StrEnum):
    AI = "ai"
    HUMAN = "human"
    EXISTING_FILE = "existing_file"