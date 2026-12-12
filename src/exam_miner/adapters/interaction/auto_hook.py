from exam_miner.core.config import SubjectConfig
from exam_miner.core.models import Classification, Problem
from exam_miner.core.states import ProblemStatus

class AutoReviewHook:
    def on_classified(self, problem: Problem, classification: Classification, subject: SubjectConfig) -> tuple[Classification, ProblemStatus]: 
        if classification.confidence >= subject.confidence_threshold:
            return (classification, ProblemStatus.CLASSIFICATION_APPROVED)
        return (classification, ProblemStatus.NEEDS_CLASSIFICATION_REVIEW)