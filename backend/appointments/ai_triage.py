def _score(data):
    urgency = str(data.get('urgency', 'MEDIUM')).upper()

    base = {
        'LOW': 20,
        'MEDIUM': 40,
        'HIGH': 70,
        'CRITICAL': 100
    }.get(urgency, 40)

    deadline = data.get('deadline_hours')

    if deadline is not None:
        try:
            deadline = float(deadline)

            if deadline <= 4:
                base += 15
            elif deadline <= 24:
                base += 10
            elif deadline <= 72:
                base += 5

        except (TypeError, ValueError):
            deadline = None

    impact = str(data.get('academic_impact', '')).lower()

    if impact == 'high':
        base += 10
    elif impact == 'medium':
        base += 5

    return max(20, min(100, int(base))), deadline