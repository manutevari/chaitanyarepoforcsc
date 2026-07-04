DEFAULT_LANGUAGE = "English"


MESSAGES = {
    "English": {
        "empty_question": "Please enter your issue before submitting.",
        "no_reference": (
            "Apologies, the chatbot cannot answer this question because the current "
            "knowledge base has no references for it."
        ),
        "multiple_options": (
            "I found multiple ways to apply for this service. "
            "Please select one option: {options}."
        ),
        "select_one_option": "Please select one option to continue.",
        "unsupported_language": (
            "For this preferred language selection, the language capabilities "
            "need to be extended. Please continue with English only."
        ),
        "reference_documents": "Reference document(s):",
        "unavailable_service_offer": (
            "Apologies, {tone}I could not find this service in the current knowledge base, "
            "so I do not want to give you inaccurate information. Would you like "
            "me to create a grievance request and escalate it to CSC?"
        ),
        "ticket_created": (
            "I have created a grievance request and escalated it to CSC.\n\n"
            "Ticket id: {ticket_id}\n"
            "Service: {service_name}\n"
            "Category: {category}\n"
            "Severity: {severity}\n"
            "Escalation point: {escalation_point}\n"
            "Description: {issue_description}"
        ),
        "ticket_created_direct": (
            "I understand. I have created a grievance request and escalated it "
            "to CSC.\n\n"
            "Ticket id: {ticket_id}\n"
            "Service: {service_name}\n"
            "Category: {category}\n"
            "Severity: {severity}\n"
            "Escalation point: {escalation_point}\n"
            "Description: {issue_description}"
        ),
        "ticket_description_prompt": (
            "I can create a grievance request for {service_name}. Please describe "
            "the issue in your own words so I can categorize it correctly."
        ),
        "ticket_declined": (
            "Okay, I will not create a grievance request now. You can ask me "
            "about another service available in the knowledge base."
        ),
    },
    "Hindi": {
        "unsupported_language": (
            "For this preferred language selection, the language capabilities "
            "need to be extended. Please continue with English only."
        ),
    },
}


def get_message(key, language=DEFAULT_LANGUAGE, **kwargs):
    language_messages = MESSAGES.get(language, MESSAGES[DEFAULT_LANGUAGE])
    message = language_messages.get(key, MESSAGES[DEFAULT_LANGUAGE][key])
    return message.format(**kwargs)
