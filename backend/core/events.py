"""Deterministic CQRS projection reducer. Infrastructure supplies table schemas."""


def replay(events, primary_keys):
    projections = {table: {} for table in primary_keys}
    previous = 0
    for event in events:
        if event["sequence"] <= previous:
            raise ValueError("Events must have strictly increasing sequence numbers")
        previous = event["sequence"]
        table = event["table"]
        if table not in projections:
            raise ValueError("Unknown projection in event stream")
        row = event["row"]
        key = tuple(row[column] for column in primary_keys[table])
        if event["operation"] == "UPSERT":
            projections[table][key] = dict(row)
        elif event["operation"] == "DELETE":
            projections[table].pop(key, None)
        else:
            raise ValueError("Unknown event operation")
    return projections
