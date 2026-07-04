import ast

import gradio as gr
from html import escape

from chatbot.agent_orchestrator import achieved, blocked
from chatbot.localization import get_message
from chatbot.orchestrator import (
    answer_user_query_with_options,
    get_checklist_for_application_flow,
    get_missing_document_guidance,
)
from db.tickets import create_ticket


GRIEVANCE_ESCALATION_PREFIX = "GRIEVANCE_ESCALATION::"
TICKET_DESCRIPTION_PREFIX = "TICKET_DESCRIPTION::"
DIRECT_TICKET_CATEGORY = "User Requested Grievance"
UNAVAILABLE_SERVICE_CATEGORY = "Unavailable Service Request"


def build_contextual_user_message(user_message, chat_history):
    if not chat_history:
        return user_message

    previous_user_messages = []
    for message in chat_history:
        if isinstance(message, dict) and message.get("role") == "user":
            previous_user_messages.append(message.get("content", ""))
        elif isinstance(message, (list, tuple)) and len(message) >= 1 and message[0]:
            previous_user_messages.append(message[0])

    if not previous_user_messages:
        return user_message

    last_user_message = previous_user_messages[-1]
    return (
        f"Previous user question: {last_user_message}\n"
        f"Current user response/question: {user_message}"
    )


def append_selected_mode_context(user_message, selected_mode):
    if not selected_mode:
        return user_message

    return (
        f"Previously selected mode: {selected_mode}\n"
        f"Current user response/question: {user_message}"
    )


def is_grievance_escalation_pending(pending_question):
    return bool(
        pending_question
        and isinstance(pending_question, str)
        and pending_question.startswith(GRIEVANCE_ESCALATION_PREFIX)
    )


def get_grievance_issue_from_pending(pending_question):
    return pending_question.replace(GRIEVANCE_ESCALATION_PREFIX, "", 1).strip()


def is_ticket_description_pending(pending_question):
    return bool(
        pending_question
        and isinstance(pending_question, str)
        and pending_question.startswith(TICKET_DESCRIPTION_PREFIX)
    )


def build_ticket_description_pending(service_name, category):
    return f"{TICKET_DESCRIPTION_PREFIX}{service_name}||{category}"


def parse_ticket_description_pending(pending_question):
    value = pending_question.replace(TICKET_DESCRIPTION_PREFIX, "", 1)
    parts = value.split("||", 1)
    service_name = parts[0] if parts and parts[0] else "Requested Service"
    category = parts[1] if len(parts) > 1 and parts[1] else DIRECT_TICKET_CATEGORY
    return service_name, category


def is_explicit_ticket_request(user_message):
    text = (user_message or "").lower()
    ticket_terms = (
        "create a ticket",
        "raise a ticket",
        "open a ticket",
        "create ticket",
        "raise ticket",
        "open ticket",
        "create a grievance",
        "raise a grievance",
        "file a grievance",
        "create grievance",
        "raise grievance",
        "file grievance",
        "escalate to csc",
        "escalate this",
    )
    return any(term in text for term in ticket_terms)


def infer_ticket_service(user_message, chat_history):
    text_parts = [user_message or ""]
    if not chat_history:
        chat_history = []

    for message in reversed(chat_history):
        if isinstance(message, dict) and message.get("role") == "user":
            text_parts.append(message.get("content", ""))
        elif isinstance(message, (list, tuple)) and len(message) >= 1 and message[0]:
            text_parts.append(message[0])

    full_text = " ".join(text_parts).lower()
    known_services = {
        "pan": "PAN Card Service",
        "passport": "Passport Service",
        "electricity": "Electricity Bill Service",
        "cultural": "National Mission on Cultural Mapping",
        "agriculture": "Agriculture Service",
    }
    for keyword, service_name in known_services.items():
        if keyword in full_text:
            return service_name

    return "Requested Service"


def categorize_ticket(issue_description):
    text = (issue_description or "").lower()
    category_terms = (
        ("Documents", ("document", "proof", "id", "address", "dob", "form", "certificate")),
        ("Payment", ("payment", "paid", "fee", "wallet", "refund", "money")),
        ("Portal Access", ("login", "password", "otp", "portal", "website", "unable to access")),
        ("Application Status", ("status", "tracking", "pending", "application number")),
        ("Service Availability", ("not available", "unavailable", "not found", "service")),
        ("Governance", ("complaint", "delay", "officer", "center", "csc", "governance")),
    )
    for category, terms in category_terms:
        if any(term in text for term in terms):
            return category

    return "General Grievance"


def assess_ticket_severity(issue_description):
    text = (issue_description or "").lower()
    high_terms = (
        "corruption",
        "bribe",
        "bribery",
        "fraud",
        "illegal",
        "money demanded",
        "asked for money",
    )
    medium_terms = (
        "not helping",
        "not assisting",
        "not support",
        "no support",
        "refused",
        "delay",
        "delayed",
        "csc team",
        "csc center",
        "staff",
    )

    if any(term in text for term in high_terms):
        return "High"

    if any(term in text for term in medium_terms):
        return "Medium"

    return "Low"


def get_escalation_point(severity):
    if severity == "High":
        return "District CSC Governance Officer"

    if severity == "Medium":
        return "CSC Center Supervisor"

    return "CSC Support Team"


def create_grievance_ticket(issue_description, category, service_name):
    severity = assess_ticket_severity(issue_description)
    escalation_point = get_escalation_point(severity)
    ticket_id = create_ticket(
        user_name="Anonymous",
        issue_description=issue_description,
        category=category,
        kb_reference="User requested CSC escalation",
        priority="High",
        service_name=service_name,
        severity=severity,
        escalation_point=escalation_point,
    )
    return {
        "ticket_id": ticket_id,
        "service_name": service_name,
        "category": category,
        "severity": severity,
        "escalation_point": escalation_point,
        "issue_description": issue_description,
    }


def format_ticket_created_message(language, ticket, direct=False):
    message_key = "ticket_created_direct" if direct else "ticket_created"
    return get_message(
        message_key,
        language,
        ticket_id=ticket["ticket_id"],
        service_name=ticket["service_name"],
        category=ticket["category"],
        severity=ticket["severity"],
        escalation_point=ticket["escalation_point"],
        issue_description=ticket["issue_description"],
    )


def to_display_text(value):
    if value is None:
        return ""

    if isinstance(value, dict):
        if "text" in value:
            return to_display_text(value.get("text"))
        if "content" in value:
            return to_display_text(value.get("content"))
        return " ".join(to_display_text(item) for item in value.values()).strip()

    if isinstance(value, (list, tuple)):
        return " ".join(
            text for text in (to_display_text(item) for item in value) if text
        ).strip()

    if isinstance(value, str):
        text = value.strip()
        if text.startswith(("{", "[")) and ("'text'" in text or '"text"' in text):
            try:
                return to_display_text(ast.literal_eval(text))
            except (SyntaxError, ValueError):
                return text
        return text

    return str(value)


def append_chat_message(chat_history, role, content):
    if chat_history is None:
        chat_history = []

    chat_history.append({
        "role": role,
        "content": to_display_text(content),
    })

    return chat_history


def normalize_chat_history(chat_history):
    normalized_history = []
    for message in chat_history or []:
        if isinstance(message, dict):
            normalized_history.append({
                "role": message.get("role", "assistant"),
                "content": to_display_text(message.get("content", "")),
            })
        elif isinstance(message, (list, tuple)) and len(message) >= 2:
            user_text, assistant_text = message[0], message[1]
            if user_text:
                normalized_history.append({"role": "user", "content": to_display_text(user_text)})
            if assistant_text:
                normalized_history.append({"role": "assistant", "content": to_display_text(assistant_text)})

    return normalized_history


def create_ticket_or_error(issue_description, category, service_name, language, direct=False):
    try:
        ticket = create_grievance_ticket(issue_description, category, service_name)
        return format_ticket_created_message(language, ticket, direct=direct)
    except Exception as error:
        return (
            "I could not create the grievance ticket right now. "
            f"Please try again. Error: {error}"
        )


def handle_grievance_escalation_selection(selected_option, pending_question, chat_history, language):
    if chat_history is None:
        chat_history = []

    normalized_option = (selected_option or "").strip().lower()
    if normalized_option == "yes":
        service_name = infer_ticket_service(
            get_grievance_issue_from_pending(pending_question),
            chat_history,
        )
        append_chat_message(chat_history, "user", "Yes")
        append_chat_message(
            chat_history,
            "assistant",
            get_message("ticket_description_prompt", language, service_name=service_name),
        )
        return (
            chat_history,
            build_ticket_description_pending(service_name, UNAVAILABLE_SERVICE_CATEGORY),
        )
    elif normalized_option == "no":
        append_chat_message(chat_history, "user", "No")
        append_chat_message(chat_history, "assistant", get_message("ticket_declined", language))
    else:
        append_chat_message(chat_history, "assistant", get_message("select_one_option", language))
        return chat_history, pending_question

    return chat_history, ""


def evaluate_documents_and_update_chat(
    selected_documents,
    required_documents,
    chat_history,
    language,
):
    chat_history = normalize_chat_history(chat_history)

    selected_documents = selected_documents or []
    required_documents = required_documents or []
    missing_documents = [
        document
        for document in required_documents
        if document not in selected_documents
    ]

    if missing_documents:
        missing_text = "\n".join([f"- {document}" for document in missing_documents])
        guidance = get_missing_document_guidance(missing_documents, language)
        append_chat_message(
            chat_history,
            "assistant",
            f"Missing mandatory document(s):\n{missing_text}\n\n{guidance}",
        )
        return chat_history, False

    append_chat_message(
        chat_history,
        "assistant",
        (
            "Your selected documents meet the current requirement. "
            "Would you like to generate a printable checklist for offline submission?"
        ),
    )
    return chat_history, True


def chat_with_user(
    user_message,
    chat_history,
    language,
    pending_question,
    selected_documents,
    required_documents,
    document_flow_active,
    selected_mode_state,
):
    chat_history = normalize_chat_history(chat_history)

    if is_ticket_description_pending(pending_question):
        service_name, fallback_category = parse_ticket_description_pending(pending_question)
        issue_description = (user_message or "").strip()
        if not issue_description:
            append_chat_message(
                chat_history,
                "assistant",
                get_message("ticket_description_prompt", language, service_name=service_name),
            )
            return (
                "",
                chat_history,
                gr.update(choices=[], value=None, visible=False),
                pending_question,
                gr.update(choices=[], value=[], visible=False),
                gr.update(visible=False),
                gr.update(choices=[], value=None, visible=False),
                gr.update(visible=False),
                gr.update(value="", visible=False),
                [],
                False,
                selected_mode_state,
            )

        category = categorize_ticket(issue_description) or fallback_category
        response = create_ticket_or_error(
            issue_description,
            category,
            service_name,
            language,
            direct=True,
        )
        append_chat_message(chat_history, "user", user_message)
        append_chat_message(chat_history, "assistant", response)
        return (
            "",
            chat_history,
            gr.update(choices=[], value=None, visible=False),
            "",
            gr.update(choices=[], value=[], visible=False),
            gr.update(visible=False),
            gr.update(choices=[], value=None, visible=False),
            gr.update(visible=False),
            gr.update(value="", visible=False),
            [],
            False,
            selected_mode_state,
        )

    if is_explicit_ticket_request(user_message):
        service_name = infer_ticket_service(user_message, chat_history)
        append_chat_message(chat_history, "user", user_message)
        append_chat_message(
            chat_history,
            "assistant",
            get_message("ticket_description_prompt", language, service_name=service_name),
        )
        return (
            "",
            chat_history,
            gr.update(choices=[], value=None, visible=False),
            build_ticket_description_pending(service_name, DIRECT_TICKET_CATEGORY),
            gr.update(choices=[], value=[], visible=False),
            gr.update(visible=False),
            gr.update(choices=[], value=None, visible=False),
            gr.update(visible=False),
            gr.update(value="", visible=False),
            [],
            False,
            selected_mode_state,
        )

    if document_flow_active:
        chat_history, can_print = evaluate_documents_and_update_chat(
            selected_documents,
            required_documents,
            chat_history,
            language,
        )
        return (
            "",
            chat_history,
            gr.update(choices=[], value=None, visible=False),
            "",
            gr.update(visible=True),
            gr.update(visible=True),
            gr.update(choices=["Yes", "No"], value=None, visible=can_print),
            gr.update(visible=can_print),
            gr.update(value="", visible=False),
            required_documents,
            not can_print,
            selected_mode_state,
        )

    contextual_message = build_contextual_user_message(user_message, chat_history)
    contextual_message = append_selected_mode_context(contextual_message, selected_mode_state)
    response, options = answer_user_query_with_options(contextual_message, language)
    append_chat_message(chat_history, "user", user_message)
    append_chat_message(chat_history, "assistant", response)

    if options:
        pending_value = contextual_message
        if options == ["Yes", "No"] and "grievance request" in response.lower():
            pending_value = f"{GRIEVANCE_ESCALATION_PREFIX}{contextual_message}"

        return (
            "",
            chat_history,
            gr.update(choices=options, value=None, visible=True),
            pending_value,
            gr.update(choices=[], value=[], visible=False),
            gr.update(visible=False),
            gr.update(choices=[], value=None, visible=False),
            gr.update(visible=False),
            gr.update(value="", visible=False),
            [],
            False,
            selected_mode_state,
        )

    required_documents = get_checklist_for_application_flow(contextual_message)
    if required_documents:
        append_chat_message(
            chat_history,
            "assistant",
            "Please select the documents you currently have, then click Validate Documents or Send.",
        )
        return (
            "",
            chat_history,
            gr.update(choices=[], value=None, visible=False),
            "",
            gr.update(choices=required_documents, value=[], visible=True),
            gr.update(visible=True),
            gr.update(choices=[], value=None, visible=False),
            gr.update(visible=False),
            gr.update(value="", visible=False),
            required_documents,
            True,
            selected_mode_state,
        )

    return (
        "",
        chat_history,
        gr.update(choices=[], value=None, visible=False),
        "",
        gr.update(choices=[], value=[], visible=False),
        gr.update(visible=False),
        gr.update(choices=[], value=None, visible=False),
        gr.update(visible=False),
        gr.update(value="", visible=False),
        [],
        False,
        selected_mode_state,
    )


def continue_with_selected_option_impl(selected_option, pending_question, chat_history, language):
    chat_history = normalize_chat_history(chat_history)

    if is_grievance_escalation_pending(pending_question):
        chat_history, pending_question = handle_grievance_escalation_selection(
            selected_option,
            pending_question,
            chat_history,
            language,
        )
        return (
            chat_history,
            gr.update(choices=[], value=None, visible=False),
            pending_question,
            gr.update(choices=[], value=[], visible=False),
            gr.update(visible=False),
            gr.update(choices=[], value=None, visible=False),
            gr.update(visible=False),
            gr.update(value="", visible=False),
            [],
            False,
            "",
        )

    if not pending_question:
        return (
            chat_history,
            gr.update(choices=[], value=None, visible=False),
            "",
            gr.update(choices=[], value=[], visible=False),
            gr.update(visible=False),
            gr.update(choices=[], value=None, visible=False),
            gr.update(visible=False),
            gr.update(value="", visible=False),
            [],
            False,
            selected_option,
        )

    if not selected_option:
        append_chat_message(chat_history, "assistant", get_message("select_one_option", language))
        return (
            chat_history,
            gr.update(visible=True),
            pending_question,
            gr.update(choices=[], value=[], visible=False),
            gr.update(visible=False),
            gr.update(choices=[], value=None, visible=False),
            gr.update(visible=False),
            gr.update(value="", visible=False),
            [],
            False,
            selected_option,
        )

    follow_up_message = (
        f"{pending_question}\n"
        f"Current user response/question: {selected_option}"
    )
    try:
        response, _ = answer_user_query_with_options(follow_up_message, language)
    except Exception as error:
        append_chat_message(chat_history, "user", selected_option)
        append_chat_message(
            chat_history,
            "assistant",
            f"Sorry, I could not complete this step. Error: {error}",
        )
        return (
            chat_history,
            gr.update(choices=[], value=None, visible=False),
            "",
            gr.update(choices=[], value=[], visible=False),
            gr.update(visible=False),
            gr.update(choices=[], value=None, visible=False),
            gr.update(visible=False),
            gr.update(value="", visible=False),
            [],
            False,
            selected_option,
        )

    append_chat_message(chat_history, "user", selected_option)
    append_chat_message(chat_history, "assistant", response)

    try:
        required_documents = get_checklist_for_application_flow(follow_up_message, selected_option)
    except Exception:
        required_documents = []
    if required_documents:
        append_chat_message(
            chat_history,
            "assistant",
            "Please select the documents you currently have, then click Validate Documents or Send.",
        )
        return (
            chat_history,
            gr.update(choices=[], value=None, visible=False),
            "",
            gr.update(choices=required_documents, value=[], visible=True),
            gr.update(visible=True),
            gr.update(choices=[], value=None, visible=False),
            gr.update(visible=False),
            gr.update(value="", visible=False),
            required_documents,
            True,
            selected_option,
        )

    return (
        chat_history,
        gr.update(choices=[], value=None, visible=False),
        "",
        gr.update(choices=[], value=[], visible=False),
        gr.update(visible=False),
        gr.update(choices=[], value=None, visible=False),
        gr.update(visible=False),
        gr.update(value="", visible=False),
        [],
        False,
        selected_option,
    )


def continue_with_selected_option(selected_option, pending_question, chat_history, language):
    try:
        return continue_with_selected_option_impl(
            selected_option,
            pending_question,
            chat_history,
            language,
        )
    except Exception as error:
        chat_history = normalize_chat_history(chat_history)
        append_chat_message(
            chat_history,
            "assistant",
            f"Sorry, I could not continue with the selected option. Error: {error}",
        )
        return (
            chat_history,
            gr.update(choices=[], value=None, visible=False),
            "",
            gr.update(choices=[], value=[], visible=False),
            gr.update(visible=False),
            gr.update(choices=[], value=None, visible=False),
            gr.update(visible=False),
            gr.update(value="", visible=False),
            [],
            False,
            "",
        )


def validate_document_checklist(selected_documents, required_documents, chat_history, language):
    chat_history = normalize_chat_history(chat_history)
    chat_history, can_print = evaluate_documents_and_update_chat(
        selected_documents,
        required_documents,
        chat_history,
        language,
    )
    return (
        chat_history,
        gr.update(choices=["Yes", "No"], value=None, visible=can_print),
        gr.update(visible=can_print),
        gr.update(value="", visible=False),
    )


def generate_printable_checklist(selected_documents, required_documents):
    selected_documents = selected_documents or []
    required_documents = required_documents or []
    selected_set = set(selected_documents)

    checklist_items = "\n".join([
        f"- [{'x' if document in selected_set else ' '}] {document}"
        for document in required_documents
    ])

    return gr.update(
        value=(
            "## Printable Document Checklist\n\n"
            "### Mandatory Documents\n"
            f"{checklist_items}"
        ),
        visible=True,
    )


def get_chat_message_content(message):
    if isinstance(message, dict):
        return to_display_text(message.get("content", ""))

    if isinstance(message, (list, tuple)) and len(message) >= 2:
        return to_display_text(message[1])

    return to_display_text(getattr(message, "content", ""))


def get_chat_message_role(message):
    if isinstance(message, dict):
        return message.get("role", "")

    return getattr(message, "role", "")


def infer_requested_service(chat_history):
    user_messages = []
    for message in chat_history:
        if isinstance(message, (list, tuple)) and len(message) >= 1:
            user_messages.append(to_display_text(message[0]))
        elif get_chat_message_role(message) == "user":
            user_messages.append(get_chat_message_content(message))

    full_text = " ".join(user_messages).lower()

    if "pan" in full_text:
        return "PAN Card Service"

    return "Requested Service"


def build_printable_summary_html(service_name, selected_mode, selected_documents, required_documents):
    selected_documents = [to_display_text(document) for document in (selected_documents or [])]
    required_documents = [to_display_text(document) for document in (required_documents or [])]
    selected_set = set(selected_documents)

    checklist_items = []
    for document in required_documents:
        has_document = document in selected_set
        checked = "checked" if has_document else ""
        checklist_items.append(
            "<li>"
            f"<input type='checkbox' {checked} disabled> "
            f"{escape(document)}"
            "</li>"
        )

    attested_documents = ", ".join(selected_documents) if selected_documents else "None selected"

    return (
        "<style>"
        ".summary-card{border:1px solid #ddd;border-radius:6px;padding:18px;margin-top:12px;color:#222;}"
        ".summary-card h2{font-size:22px;margin:0 0 12px;}"
        ".summary-card h3{font-size:18px;margin:18px 0 8px;}"
        ".summary-card p{margin:6px 0;}"
        ".summary-note{background:#f7f7f7;border:1px solid #e2e2e2;border-radius:6px;padding:12px;margin:14px 0;}"
        "ul{list-style:none;padding-left:0;margin-top:16px;}"
        "li{font-size:16px;margin:10px 0;}"
        "input{width:16px;height:16px;margin-right:8px;}"
        "</style>"
        "<div class='summary-card'>"
        "<h2>Offline Service Submission Summary</h2>"
        f"<p><strong>Service requested:</strong> {escape(service_name)}</p>"
        f"<p><strong>Mode of request:</strong> {escape(selected_mode or 'Not specified')}</p>"
        "<div class='summary-note'>"
        "<p><strong>User attestation:</strong> The user has confirmed that they currently have the following document(s):</p>"
        f"<p>{escape(attested_documents)}</p>"
        "</div>"
        "<h3>Mandatory Documents</h3>"
        f"<ul>{''.join(checklist_items)}</ul>"
        "<p>This summary can be shared with the offline service representative to continue the manual submission process.</p>"
        "<p><strong>Print:</strong> Use the browser print option for this page.</p>"
        "</div>"
    )


def run_summary_agent(chat_history, selected_mode, selected_documents, required_documents):
    service_name = infer_requested_service(chat_history)
    summary_html = build_printable_summary_html(
        service_name,
        selected_mode,
        selected_documents,
        required_documents,
    )
    return achieved("summary_agent", summary_html)


def handle_print_confirmation(
    print_confirmation,
    selected_documents,
    required_documents,
    chat_history,
    selected_mode_state,
):
    chat_history = normalize_chat_history(chat_history)

    if print_confirmation == "Yes":
        append_chat_message(chat_history, "user", "Yes")
        try:
            result = run_summary_agent(
                chat_history,
                selected_mode_state,
                selected_documents,
                required_documents,
            )
            append_chat_message(chat_history, "assistant", "Printable summary generated below.")
        except Exception as error:
            result = blocked(
                "summary_agent",
                "",
                f"Printable summary generation failed: {error}",
            )
            append_chat_message(
                chat_history,
                "assistant",
                (
                    "Sorry, I could not generate the printable summary. "
                    "Please validate the documents again and retry."
                ),
            )

        return (
            chat_history,
            gr.update(value=None, visible=False),
            gr.update(visible=False),
            gr.update(value=result.output, visible=bool(result.output)),
        )

    if print_confirmation == "No":
        result = blocked(
            "summary_agent",
            "",
            "User declined printable summary generation.",
        )
        append_chat_message(chat_history, "user", "No")
        append_chat_message(chat_history, "assistant", "Okay, printable checklist skipped.")
        return (
            chat_history,
            gr.update(value=None, visible=False),
            gr.update(visible=False),
            gr.update(value=result.output, visible=False),
        )

    return (
        chat_history,
        gr.update(visible=True),
        gr.update(visible=True),
        gr.update(value="", visible=False),
    )


def launch_ui():
    with gr.Blocks() as demo:
        gr.Markdown("## Grievance Redressal Chatbot")

        language = gr.Dropdown(
            choices=["English", "Hindi"],
            label="Preferred Language",
            value=None,
            interactive=True,
        )

        with gr.Column(visible=False) as chat_section:
            chatbot = gr.Chatbot(label="Chat")
            option_selector = gr.Radio(
                choices=[],
                label="Select one option",
                visible=False,
            )
            document_checklist = gr.CheckboxGroup(
                choices=[],
                label="Documents you have",
                visible=False,
            )
            validate_documents_btn = gr.Button("Validate Documents", visible=False)
            print_checklist_selector = gr.Radio(
                choices=[],
                label="Generate printable checklist?",
                visible=False,
            )
            confirm_print_btn = gr.Button("Confirm", visible=False)
            printable_checklist = gr.HTML(visible=False)
            user_message = gr.Textbox(
                label="Your question",
                lines=3,
                placeholder="Type your grievance or question here...",
            )
            submit_btn = gr.Button("Send")

        output = gr.Textbox(label="Status")
        pending_question = gr.State("")
        required_documents_state = gr.State([])
        document_flow_active = gr.State(False)
        selected_mode_state = gr.State("")

        def handle_language_selection(lang):
            if lang == "Hindi":
                return (
                    gr.update(visible=False),
                    [],
                    gr.update(value=get_message("unsupported_language", lang)),
                    )
            if lang == "English":
                return (
                    gr.update(visible=True),
                    [],
                    gr.update(value=""),
                    )

            return (
                gr.update(visible=False),
                [],
                gr.update(value="Please select your preferred language."),
                )

        language.change(
            handle_language_selection,
            inputs=[language],
            outputs=[chat_section, chatbot, output],
            )

        submit_btn.click(
            chat_with_user,
            inputs=[
                user_message,
                chatbot,
                language,
                pending_question,
                document_checklist,
                required_documents_state,
                document_flow_active,
                selected_mode_state,
            ],
            outputs=[
                user_message,
                chatbot,
                option_selector,
                pending_question,
                document_checklist,
                validate_documents_btn,
                print_checklist_selector,
                confirm_print_btn,
                printable_checklist,
                required_documents_state,
                document_flow_active,
                selected_mode_state,
            ],
        )

        user_message.submit(
            chat_with_user,
            inputs=[
                user_message,
                chatbot,
                language,
                pending_question,
                document_checklist,
                required_documents_state,
                document_flow_active,
                selected_mode_state,
            ],
            outputs=[
                user_message,
                chatbot,
                option_selector,
                pending_question,
                document_checklist,
                validate_documents_btn,
                print_checklist_selector,
                confirm_print_btn,
                printable_checklist,
                required_documents_state,
                document_flow_active,
                selected_mode_state,
            ],
        )

        option_selector.select(
            continue_with_selected_option,
            inputs=[option_selector, pending_question, chatbot, language],
            outputs=[
                chatbot,
                option_selector,
                pending_question,
                document_checklist,
                validate_documents_btn,
                print_checklist_selector,
                confirm_print_btn,
                printable_checklist,
                required_documents_state,
                document_flow_active,
                selected_mode_state,
            ],
        )

        validate_documents_btn.click(
            validate_document_checklist,
            inputs=[document_checklist, required_documents_state, chatbot, language],
            outputs=[chatbot, print_checklist_selector, confirm_print_btn, printable_checklist],
        )

        confirm_print_btn.click(
            handle_print_confirmation,
            inputs=[
                print_checklist_selector,
                document_checklist,
                required_documents_state,
                chatbot,
                selected_mode_state,
            ],
            outputs=[chatbot, print_checklist_selector, confirm_print_btn, printable_checklist],
        )

    demo.launch(share=True) ##demo.launch()
