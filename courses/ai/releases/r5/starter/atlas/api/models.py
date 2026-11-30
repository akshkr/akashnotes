# atlas/api/models.py: R5 imports the request/response models from here; Day 77 defined them in events.py.
from atlas.api.events import (Answer, AskRequest, AskResponse, Citation,  # noqa: F401
                              InvestigateRequest, TriageRequest)
