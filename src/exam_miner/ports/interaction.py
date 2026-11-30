from typing import Protocol

from exam_miner.core.config import SubjectConfig
from exam_miner.core.models import Classification, Problem
from exam_miner.core.states import ProblemStatus

class InteractionHook(Protocol):
    def on_classified(
        self, 
        problem: Problem, 
        classification: Classification, 
        subject: SubjectConfig
    ) -> tuple[Classification, ProblemStatus]: ...