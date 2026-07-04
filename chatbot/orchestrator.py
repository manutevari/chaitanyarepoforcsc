import os
import re

from chatbot.agent_orchestrator import achieved, blocked, build_agent_prompt
from chatbot.llm import query_gemini, query_openai
from chatbot.localization import get_message
from chatbot.rag import query_kb
from config.llm_config import (
    GOOGLE_GEMINI_API_KEY,
    LANGCHAIN_API_KEY,
    LANGCHAIN_PROJECT,
    LANGCHAIN_TRACING_V2,
    OPENAI_API_KEY,
)


MAX_KB_DISTANCE = 1.6
MAX_KEYWORD_BACKED_DISTANCE = 2.2
MIN_KEYWORD_LENGTH = 3


def configure_langsmith():
    if LANGCHAIN_API_KEY:
        os.environ["LANGCHAIN_TRACING_V2"] = LANGCHAIN_TRACING_V2
        os.environ["LANGCHAIN_API_KEY"] = LANGCHAIN_API_KEY
        os.environ["LANGCHAIN_PROJECT"] = LANGCHAIN_PROJECT


def build_prompt(issue_description, language, kb_results):
    context = "\n\n---\n\n".join([r["chunk"] for r in kb_results])
    return build_agent_prompt(
        agent_name="answer_agent",
        skill_name="grounded_kb_answer",
        user_query=issue_description,
        language=language,
        kb_context=context,
    )


def get_greeting_response():
    return (
        "Hello! I'm here to help. Please tell me which service or grievance "
        "you need support with."
    )


def get_greeting_response():
    return (
        "Hello! I'm here to help. Please tell me which service or grievance "
        "you need support with."
    )


def build_missing_document_guidance_prompt(missing_documents, language, kb_results):
    context = "\n\n---\n\n".join([r["chunk"] for r in kb_results])
    missing_text = ", ".join(missing_documents)
    return build_agent_prompt(
        agent_name="missing_document_agent",
        skill_name="missing_document_guidance",
        user_query=(
            "Explain how the user can obtain or create these missing mandatory "
            f"documents: {missing_text}. If the KB context does not clearly "
            "explain this, return exactly: "
            f"{get_missing_document_fallback(missing_documents)}"
        ),
        language=language,
        kb_context=context,
    )


def get_reference_text(kb_results, language):
    unique_references = []
    seen_references = set()

    for result in kb_results:
        reference = result.get("reference", {
            "type": "document",
            "value": result.get("source", "Unknown source"),
        })
        reference_key = (reference["type"], reference["value"])

        if reference_key not in seen_references:
            seen_references.add(reference_key)
            unique_references.append(reference)

    references = "\n".join([f"- {reference['value']}" for reference in unique_references])
    reference_label = get_message("reference_documents", language)
    return f"\n\n{reference_label}\n{references}"


def get_missing_document_fallback(missing_documents):
    missing_text = "\n".join([f"- {document}" for document in missing_documents])
    return (
        "Currently I dont have a clear information about how to get the missing "
        "documented listed below please reach out to nearest csc center for "
        "assistance.\n\n"
        f"Missing document(s):\n{missing_text}"
    )


def has_document_obtainment_guidance(missing_documents, kb_results):
    guidance_terms = (
        "apply",
        "create",
        "generate",
        "download",
        "obtain",
        "get ",
        "issued",
    )

    for document in missing_documents:
        document_terms = [
            term
            for term in re.findall(r"[a-zA-Z0-9]+", document.lower())
            if len(term) >= MIN_KEYWORD_LENGTH
        ]
        for result in kb_results:
            chunk = result["chunk"].lower()
            for term in document_terms:
                for match in re.finditer(re.escape(term), chunk):
                    start = max(match.start() - 120, 0)
                    end = min(match.end() + 120, len(chunk))
                    nearby_text = chunk[start:end]
                    if any(guidance_term in nearby_text for guidance_term in guidance_terms):
                        return True

    return False


def get_current_user_text(issue_description):
    matches = re.findall(
        r"Current user response/question:\s*(.*?)(?=\nCurrent user response/question:|\Z)",
        issue_description,
        flags=re.IGNORECASE | re.DOTALL,
    )
    if matches:
        return matches[-1].strip().lower()

    return issue_description.lower()


def build_mode_terms(mode):
    normalized_mode = mode.lower()
    base_term = normalized_mode.replace(" mode", "").strip()
    terms = {normalized_mode}

    if base_term:
        terms.add(base_term)

    return terms


def detect_selected_service_mode(issue_description, available_modes):
    current_text = get_current_user_text(issue_description)

    for mode in available_modes:
        if any(term in current_text for term in build_mode_terms(mode)):
            return mode

    previous_mode_match = re.search(
        r"Previously selected mode:\s*(.*)",
        issue_description,
        flags=re.IGNORECASE,
    )
    if previous_mode_match:
        previous_mode = previous_mode_match.group(1).strip()
        for mode in available_modes:
            if previous_mode.lower() == mode.lower():
                return mode

    return None


def detect_available_service_modes(kb_results):
    context = "\n".join([r["chunk"] for r in kb_results])
    mode_matches = re.findall(
        r"\b([A-Z][A-Za-z0-9-]*(?:\s+[A-Z][A-Za-z0-9-]*)?\s+Mode)\b",
        context,
    )

    return sorted(dict.fromkeys(mode_matches))


def filter_results_for_mode(kb_results, selected_mode):
    if not selected_mode:
        return kb_results

    terms = build_mode_terms(selected_mode)
    filtered_results = [
        result
        for result in kb_results
        if any(term in result["chunk"].lower() for term in terms)
    ]

    return filtered_results or kb_results


def is_application_flow(issue_description):
    current_text = get_current_user_text(issue_description)
    full_text = issue_description.lower()
    apply_terms = ("apply", "application", "new", "dont have", "don't have")
    return any(term in current_text for term in apply_terms) or any(
        term in full_text for term in apply_terms
    )


def is_service_intent(issue_description):
    current_text = get_current_user_text(issue_description)
    service_terms = (
        "apply",
        "application",
        "service",
        "documents",
        "proof",
        "status",
        "track",
        "payment",
        "portal",
        "pan",
        "card",
    )
    return any(term in current_text for term in service_terms)


def is_frustrated_tone(issue_description):
    current_text = get_current_user_text(issue_description)
    frustration_terms = (
        "frustrated",
        "angry",
        "upset",
        "irritated",
        "annoyed",
        "fed up",
        "not working",
        "waste",
        "bad service",
        "terrible",
        "useless",
        "problem",
        "issue",
        "complaint",
    )
    return any(term in current_text for term in frustration_terms)


def build_unavailable_service_offer(issue_description, language):
    tone = ""
    if is_frustrated_tone(issue_description):
        tone = "I understand this can be frustrating. "

    return get_message("unavailable_service_offer", language, tone=tone)


def extract_required_documents(kb_results):
    context = "\n".join([result["chunk"] for result in kb_results])
    requirement_context = get_required_document_context(context)
    document_candidates = []

    if not requirement_context:
        return []

    extraction_patterns = (
        r"\b[A-Za-z][A-Za-z0-9/ -]{0,40}\s+Proof\b",
        r"\b[A-Za-z][A-Za-z0-9/ -]{0,40}\s+ID\b",
        r"\bForm\s+[0-9A-Za-z]+\b",
        r"\b[A-Za-z][A-Za-z0-9/ -]{0,40}\s+Card\b",
    )

    for pattern in extraction_patterns:
        for match in re.finditer(pattern, requirement_context, flags=re.IGNORECASE):
            value = clean_document_candidate(match.group(0))
            if value and value not in document_candidates:
                document_candidates.append(value)

    return document_candidates


def get_required_document_context(context):
    sentences = re.split(r"(?<=[.!?])\s+|(?:\bStep\s+\d+\s*:)", context)
    requirement_terms = (
        "required",
        "requirement",
        "must be submitted",
        "must submit",
        "needed",
        "documents that will be uploaded",
        "select documents",
        "supporting documents",
        "hard copy of all the documents",
    )

    relevant_sentences = [
        sentence
        for sentence in sentences
        if any(term in sentence.lower() for term in requirement_terms)
    ]

    return " ".join(relevant_sentences)


def clean_document_candidate(value):
    value = re.sub(r"\s+", " ", value).strip(" .,:;)")
    value = re.sub(
        r"^(and|or|as|the|all|required|select|documents that will be uploaded as)\s+",
        "",
        value,
        flags=re.IGNORECASE,
    ).strip()

    if len(value.split()) > 6:
        return ""

    blocked_terms = ("authentication", "generated", "fetched", "option")
    if any(term in value.lower() for term in blocked_terms):
        return ""

    return value[:1].upper() + value[1:]


def get_document_checklist(issue_description, selected_mode):
    kb_results = query_kb(issue_description, top_k=8)
    available_modes = detect_available_service_modes(kb_results)
    selected_mode = selected_mode or detect_selected_service_mode(issue_description, available_modes)

    if not selected_mode:
        return []

    filtered_results = filter_results_for_mode(kb_results, selected_mode)
    return extract_required_documents(filtered_results)


def should_show_document_checklist(issue_description, selected_mode):
    return bool(selected_mode and is_application_flow(issue_description))


def get_checklist_for_application_flow(issue_description, selected_mode=None):
    kb_results = query_kb(issue_description, top_k=8)
    available_modes = detect_available_service_modes(kb_results)
    selected_mode = selected_mode or detect_selected_service_mode(issue_description, available_modes)

    if not should_show_document_checklist(issue_description, selected_mode):
        result = blocked(
            "document_agent",
            [],
            "No selected application mode or no application flow was detected.",
        )
        return result.output

    checklist = get_document_checklist(issue_description, selected_mode)
    if not checklist:
        result = blocked(
            "document_agent",
            [],
            "No mandatory document requirement was found in KB context.",
        )
        return result.output

    result = achieved("document_agent", checklist)
    return result.output


def get_missing_document_guidance(missing_documents, language, llm_choice="openai"):
    missing_documents = missing_documents or []
    if not missing_documents:
        return ""

    fallback = get_missing_document_fallback(missing_documents)
    guidance_query = (
        "How can a user obtain or create these mandatory documents: "
        f"{', '.join(missing_documents)}?"
    )
    kb_results = query_kb(guidance_query, top_k=8)

    if not has_confident_kb_match(guidance_query, kb_results):
        result = blocked(
            "missing_document_agent",
            fallback,
            "No confident KB context was found for missing document guidance.",
        )
        return result.output

    if not has_document_obtainment_guidance(missing_documents, kb_results):
        result = blocked(
            "missing_document_agent",
            fallback,
            "KB mentions the document but does not explain how to obtain it.",
        )
        return result.output

    prompt = build_missing_document_guidance_prompt(
        missing_documents,
        language,
        kb_results,
    )
    response = query_with_langchain(prompt, llm_choice)

    if is_no_reference_response(response):
        result = blocked(
            "missing_document_agent",
            fallback,
            "KB context did not explain how to obtain missing documents.",
        )
        return result.output

    result = achieved("missing_document_agent", response)
    return result.output


def select_answer_references(kb_results, selected_mode):
    if selected_mode:
        return filter_results_for_mode(kb_results, selected_mode)

    if not kb_results:
        return []

    best_reference = kb_results[0].get("reference", {
        "type": "document",
        "value": kb_results[0].get("source", "Unknown source"),
    })

    same_reference_results = [
        result
        for result in kb_results
        if result.get("reference", {}).get("value") == best_reference["value"]
    ]

    return same_reference_results or [kb_results[0]]


def extract_dynamic_stopwords(issue_description, kb_results):
    query_words = re.findall(r"[a-zA-Z0-9]+", issue_description.lower())
    query_words = {
        word
        for word in query_words
        if len(word) >= MIN_KEYWORD_LENGTH
    }

    if not query_words or not kb_results:
        return set()

    stopwords = set()
    result_count = len(kb_results)

    for word in query_words:
        appearances = sum(
            1
            for result in kb_results
            if word in f"{result['source']} {result['chunk']}".lower()
        )
        if appearances / result_count >= 0.6:
            stopwords.add(word)

    return stopwords


def extract_keywords(text, dynamic_stopwords):
    words = re.findall(r"[a-zA-Z0-9]+", text.lower())
    return {
        word
        for word in words
        if len(word) >= MIN_KEYWORD_LENGTH and word not in dynamic_stopwords
    }


def has_keyword_overlap(issue_description, kb_result, kb_results):
    dynamic_stopwords = extract_dynamic_stopwords(issue_description, kb_results)
    query_keywords = extract_keywords(issue_description, dynamic_stopwords)
    if not query_keywords:
        return False

    kb_text = f"{kb_result['source']} {kb_result['chunk']}".lower()
    return any(keyword in kb_text for keyword in query_keywords)


def has_confident_kb_match(issue_description, kb_results):
    if not kb_results:
        return False

    best_match = kb_results[0]
    if best_match.get("keyword_score", 0) > 0:
        return True

    if best_match["distance"] <= MAX_KB_DISTANCE:
        return True

    return (
        best_match["distance"] <= MAX_KEYWORD_BACKED_DISTANCE
        and has_keyword_overlap(issue_description, best_match, kb_results)
    )


def has_meaningful_keyword_match(kb_results):
    if not kb_results:
        return False

    return any(result.get("keyword_score", 0) > 0 for result in kb_results)


def query_with_langchain(prompt, llm_choice):
    configure_langsmith()

    try:
        if llm_choice == "openai":
            if not OPENAI_API_KEY:
                return (
                    "OpenAI API key is missing. Please set OPENAI_API_KEY in the .env file "
                    "or choose a configured LLM provider."
                )

            from langchain_openai import ChatOpenAI

            llm = ChatOpenAI(
                model="gpt-4o-mini",
                api_key=OPENAI_API_KEY,
                temperature=0,
            )
        else:
            if not GOOGLE_GEMINI_API_KEY:
                return (
                    "Google Gemini API key is missing. Please set GOOGLE_GEMINI_API_KEY "
                    "in the .env file or choose a configured LLM provider."
                )

            from langchain_google_genai import ChatGoogleGenerativeAI

            llm = ChatGoogleGenerativeAI(
                model="gemini-1.5-flash",
                google_api_key=GOOGLE_GEMINI_API_KEY,
                temperature=0,
            )

        response = llm.invoke(prompt)
        return response.content

    except ImportError:
        if llm_choice == "openai":
            return query_openai(prompt)
        return query_gemini(prompt)


def is_no_reference_response(response):
    response_text = response.lower()
    return (
        "current knowledge base has no references" in response_text
        or "knowledge base has no reference" in response_text
    )


def answer_user_query_with_options(issue_description, language, llm_choice="openai"):
    if not issue_description.strip():
        return get_message("empty_question", language), []
    
    if is_greeting(issue_description):
        return get_greeting_response(), []

    kb_results = query_kb(issue_description, top_k=8)

    if not has_confident_kb_match(issue_description, kb_results):
        if is_service_intent(issue_description):
            result = blocked(
                "kb_retrieval_agent",
                build_unavailable_service_offer(issue_description, language),
                "Requested service was not found in KB; grievance escalation offered.",
            )
            return result.output, ["Yes", "No"]

        result = blocked(
            "kb_retrieval_agent",
            get_message("no_reference", language),
            "No confident KB match was found.",
        )
        return result.output, []

    if not is_service_intent(issue_description) and not has_meaningful_keyword_match(kb_results):
        result = blocked(
            "kb_retrieval_agent",
            get_message("no_reference", language),
            "Generic question had no meaningful keyword match in KB.",
        )
        return result.output, []

    available_modes = detect_available_service_modes(kb_results)
    selected_mode = detect_selected_service_mode(issue_description, available_modes)

    if len(available_modes) > 1 and selected_mode is None and is_service_intent(issue_description):
        options = " or ".join(available_modes)
        result = blocked(
            "clarification_agent",
            get_message("multiple_options", language, options=options),
            "Multiple KB modes found; user selection is required.",
        )
        return result.output, available_modes

    if len(available_modes) > 1 and selected_mode is None:
        result = blocked(
            "kb_retrieval_agent",
            get_message("no_reference", language),
            "Service modes were retrieved, but the user did not ask a service-related question.",
        )
        return result.output, []

    kb_results = filter_results_for_mode(kb_results, selected_mode)

    prompt = build_prompt(issue_description, language, kb_results)
    response = query_with_langchain(prompt, llm_choice)

    if is_no_reference_response(response):
        result = blocked(
            "answer_agent",
            response,
            "LLM reported insufficient KB context.",
        )
        return result.output, []

    answer_references = select_answer_references(kb_results, selected_mode)
    result = achieved(
        "answer_agent",
        f"{response}{get_reference_text(answer_references, language)}",
    )
    return result.output, []


def answer_user_query(issue_description, language, llm_choice="openai"):
    response, _ = answer_user_query_with_options(issue_description, language, llm_choice)
    return response


#greeting function
def is_greeting(issue_description):
    text = get_current_user_text(issue_description).strip().lower()
    greetings = ("hi", "hello", "hey", "good morning", "good afternoon", "good evening", "namaste",
                 "greetings", "welcome", "howdy", "salutations", "hiya", "yo", "sup", "what's up",
                 "how's it going", "how are you", "nice to meet you", "pleasure to meet you", "good day",
                 "how are you doing", "how have you been", "long time no see", "it's been a while", "what's new",
                 "how's everything", "how's life", "how's your day", "how's your week", "how's your weekend",
                "how's your morning", "how's your afternoon", "hows your evening", "how's your night", "how's your day going", 
                 "how's your week going", "how's your weekend going", "how's your morning going", "how's your afternoon going", "how's your evening going", "how's your night going")
    return any(text == greeting or text.startswith(greeting + " ") for greeting in greetings)

def get_greeting_response():
    return (
        "Hello! I'm here to help. Please tell me which service or grievance "
        "you need support with."
    )

    if False:
        return (
            "Hello! I can help you with service process guidance, document checks, "
            "or grievance escalation. Please tell me what support you need."
        )

    return (
        "Hello! I’m here to help. Please tell me which service or grievance "
        "you need support with."
    )
