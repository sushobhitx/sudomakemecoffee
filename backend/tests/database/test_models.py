from uuid import uuid4

import pytest

from app.database.models import MessageCitation


@pytest.mark.parametrize(
    ("source_type", "source_ref", "expected"),
    [
        (
            "DOC",
            "MWI_Creator_Monetization_Policy_v4.pdf#p2",
            "[DOC: MWI_Creator_Monetization_Policy_v4.pdf#p2]",
        ),
        ("SQL", "employees:EMP-001", "[SQL: employees:EMP-001]"),
        ("LOG", "cloud_acl_audit.json:1", "[LOG: cloud_acl_audit.json:1]"),
        ("EMAIL", "EM-0001", "[EMAIL: EM-0001]"),
        ("SLACK", "SL-0001", "[SLACK: SL-0001]"),
    ],
)
def test_citation_id_uses_source_format(
    source_type: str, source_ref: str, expected: str
) -> None:
    citation = MessageCitation(
        message_id=uuid4(),
        position=0,
        source_type=source_type,
        source_ref=source_ref,
        verbatim_excerpt="Evidence excerpt",
    )

    assert citation.citation_id == expected
