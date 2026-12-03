"""Make one live Gemini request to verify local credentials and connectivity."""

from services.llm_client import GeminiClientError, generate_text


if __name__ == "__main__":
    try:
        answer = generate_text("Reply with exactly: Gemini connection successful.")
    except GeminiClientError as error:
        print(f"Gemini check failed: {error}")
        raise SystemExit(1)

    print("Gemini connection successful.")
    print(f"Model response: {answer}")
