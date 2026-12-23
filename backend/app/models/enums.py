from enum import StrEnum


class Role(StrEnum):
    EMPLOYEE = "EMPLOYEE"
    HR = "HR"
    IT = "IT"


class Department(StrEnum):
    HR = "Human Resources"
    IT = "Information Technology"
    ENGINEERING = "Engineering"
    ADMINISTRATION = "Administration"


class RequestType(StrEnum):
    ACCESS = "ACCESS"      # software access      -> IT
    ASSET = "ASSET"        # hardware/asset       -> IT
    MEETING = "MEETING"    # intro meeting        -> HR
    WFH = "WFH"            # work from home       -> HR (intake / review; approval is out of scope)


class RequestStatus(StrEnum):
    PENDING_APPROVAL = "PENDING_APPROVAL"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    COMPLETED = "COMPLETED"
