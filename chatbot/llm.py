from config.llm_config import GOOGLE_GEMINI_API_KEY, OPENAI_API_KEY


def query_openai(prompt, model="gpt-4o-mini"):
    if not OPENAI_API_KEY:
        return (
            "OpenAI API key is missing. Please set OPENAI_API_KEY in the .env file "
            "or choose a configured LLM provider."
        )

    from openai import OpenAI

    client = OpenAI(api_key=OPENAI_API_KEY)
    response = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": prompt}],
    )
    return response.choices[0].message.content


def query_gemini(prompt, model="gemini-1.5-flash"):
    if not GOOGLE_GEMINI_API_KEY:
        return (
            "Google Gemini API key is missing. Please set GOOGLE_GEMINI_API_KEY "
            "in the .env file or choose a configured LLM provider."
        )

    import google.generativeai as genai

    genai.configure(api_key=GOOGLE_GEMINI_API_KEY)
    gemini_model = genai.GenerativeModel(model)
    response = gemini_model.generate_content(prompt)
    return response.text
