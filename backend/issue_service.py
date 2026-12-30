
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from backend.models import Ticket


def analyze_issue(db, title, description):

    # Get previous tickets
    tickets = db.query(Ticket).filter(
        Ticket.description.isnot(None)
    ).all()

    if not tickets:
        return {
            "status": "New Issue Detected",
            "category": "Unknown",
            "similarity": 0,
            "suggested_support_team": "Admin Review"
        }

    # Prepare previous ticket descriptions
    old_issues = []

    for ticket in tickets:
        text = (
            str(ticket.ticket_category or "") + " " +
            str(ticket.affected_system or "") + " " +
            str(ticket.description or "")
        )
        old_issues.append(text)

    # Compare new issue with previous issues
    new_issue = title + " " + description

    vectorizer = TfidfVectorizer(stop_words="english")

    vectors = vectorizer.fit_transform(old_issues + [new_issue])

    scores = cosine_similarity(
        vectors[-1],
        vectors[:-1]
    )[0]

    best_index = scores.argmax()
    best_score = float(scores[best_index])

    matched_ticket = tickets[best_index]

    # Identify known or unknown issue
    if best_score >= 0.25:

        return {
            "status": "Known Issue",
            "category": matched_ticket.ticket_category,
            "similarity": round(best_score * 100, 2),
            "suggested_support_team": (
                matched_ticket.assigned_to or "Admin Review"
            ),
            "similar_ticket_id": matched_ticket.ticket_id
        }

    return {
        "status": "New Issue Detected",
        "category": "Unknown",
        "similarity": round(best_score * 100, 2),
        "suggested_support_team": "Admin Review"
    }
