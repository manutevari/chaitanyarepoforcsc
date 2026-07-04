# grievance-redressal-chatbot
**Agent Orchestration Summary**
This chatbot uses a simple multi-agent orchestration flow to answer user questions from the knowledge base, clarify ambiguous service choices, validate required documents, and raise grievance tickets when needed.

| Agent | Purpose |
|---|---|
| `kb_retrieval_agent` | Finds relevant information from the knowledge base using RAG. |
| `clarification_agent` | Asks the user to choose one option when multiple service modes are available, such as Digital Mode or Physical Mode. |
| `answer_agent` | Generates the final chatbot answer using only retrieved knowledge base context. |
| `document_agent` | Extracts mandatory documents required for a selected service and mode. |
| `missing_document_agent` | Guides the user when mandatory documents are missing. If the KB has no clear guidance, it asks the user to contact the nearest CSC center. |
| `summary_agent` | Creates a printable service/document checklist summary for offline submission. |
| `ticket_agent` / grievance flow | Creates a grievance ticket when the service is unavailable or when the user explicitly asks to raise a ticket. |

User Message
    ↓
Language Check
    ↓
Knowledge Base Retrieval
    ↓
Intent / Context Check
    ↓
Relevant Agent Selection
    ↓
Final Response Displayed in Chatbot UI

**Detailed Flow**
1) User enters a question
    The user selects the preferred language.
    The user enters a service question, grievance, or general query.

2) Knowledge base retrieval
    The kb_retrieval_agent searches the local knowledge base.
    If matching references are found, the chatbot continues.
    If no matching references are found, the chatbot does not hallucinate and returns a safe response.

3) Clarification if multiple options exist
    If the knowledge base contains multiple ways to complete a service, the clarification_agent asks the user to select one option.
    Example:Digital Mode
    Physical Mode


4) Answer generation
    Once the user’s intent is clear, the answer_agent prepares the final response.
    The answer is generated only from retrieved knowledge base content.
    Reference documents are shown only when a valid answer is found.

5) Document checklist flow
    For service application flows, the document_agent identifies mandatory documents.
    The chatbot displays the required document checklist.
    The user selects which documents they currently have.

6) Document validation
    The chatbot compares:Mandatory documents vs Documents selected by user
    If documents are missing, the missing_document_agent provides guidance from the knowledge base.
    If no guidance is available, the chatbot asks the user to contact the nearest CSC center.

7) Printable summary
    If the user has the mandatory documents, the chatbot asks whether a printable checklist is needed.
    The summary_agent generates a clean summary containing:Service requested
    Selected mode
    Mandatory documents
    Documents confirmed by user
    This can be printed and shared with an offline service representative.

8) Grievance ticket flow
    If the requested service is not available in the knowledge base, the chatbot offers to create a grievance ticket.
    If the user explicitly asks to raise a ticket, the chatbot asks for issue details.
    The ticket flow captures:Ticket ID
    Service name
    Issue category
    Severity
    Escalation point
    Description
    

**Agent Connection Flow**

kb_retrieval_agent
    ↓
clarification_agent
    ↓
answer_agent
    ↓
document_agent
    ↓
missing_document_agent
    ↓
summary_agent

**For unavailable services or user complaints:**

kb_retrieval_agent
    ↓
grievance / ticket flow
    ↓
Ticket ID displayed to user

**How Output Is Displayed**

All outputs are displayed in the Gradio chatbot interface.
The chatbot can display:
    Direct answer from the knowledge base
    Service mode selection options
    Required document checklist
    Missing document guidance
    Printable document summary
    Grievance ticket details

**Guardrail Behavior**
The chatbot follows strict guardrails:
    It answers only from the knowledge base.
    It does not assume missing information.
    It does not hallucinate.
    If no reliable reference exists, it clearly says that the knowledge base has no references.
    For out-of-context questions, it starts with an apology and avoids giving unsupported answers
