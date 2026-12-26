db = db.getSiblingDB("visitline")
db.audit.find(
  {"decision.human": true},
  {_id: 0, day: 1, "call.id": 1, "ticket.priority": 1, "ticket.allow_phone": 1, "decision.reason": 1}
).sort({"call.id": 1})
