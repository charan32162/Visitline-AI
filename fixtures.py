"""Invented customers. Slot numbers are local start hours, each window is two hours."""

from dataclasses import dataclass

TEAM = ("Asha", "Dev", "Noor")
HOURS = (9, 11, 14, 16)


@dataclass(frozen=True)
class Call:
    id: int
    name: str
    tech: str
    hour: int
    key: str | None
    reply: str = ""
    question: str = ""


CALLS = [
    Call(1, "Ravi", "Noor", 9, "7"),
    Call(2, "Mina", "Dev", 9, None),
    Call(3, "Neha", "Asha", 9, "1", "Actually, I will not be home"),
    Call(4, "Kabir", "Asha", 11, "3", "Come sometime after lunch, maybe"),
    Call(5, "Isha", "Dev", 11, "3", "Washer leaks, near City Mall, 2 pm"),
    Call(
        6, "Arun", "Noor", 11, "1", "Burning smell from fridge, near Lake Road, 11 am"
    ),
    Call(
        7,
        "Sana",
        "Asha",
        14,
        "1",
        "AC leaks, near East Gate, 2 pm",
        "How much will the repair cost?",
    ),
    Call(8, "Kiran", "Dev", 14, "1", "Do not call me again"),
    Call(9, "Leela", "Dev", 16, "2"),
    Call(
        10,
        "Raj",
        "Noor",
        14,
        "1",
        "Fridge not cooling, near City Mall, 2 pm",
        "What is the inspection fee?",
    ),
]
# ID, name, pre-approved windows in preference order. FIFO among compatible customers.
WAIT = [
    (11, "Anu", (9,)),
    (12, "Vijay", (11,)),
    (13, "Tara", (16, 14)),
    (14, "Jai", (16,)),
]
