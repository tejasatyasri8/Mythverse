import { ChatRequest, ChatResponse } from "../types/chat";

const API_URL = (
    process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000"
).replace(/\/+$/, "");

// Render's free tier can need ~50s to wake up, so allow a generous timeout.
const REQUEST_TIMEOUT_MS = 90_000;

/** Fire-and-forget ping so a sleeping backend starts waking up as soon as the page opens. */
export function warmUpBackend(): void {
    fetch(`${API_URL}/health`).catch(() => {
        // Ignore: this is only a wake-up call.
    });
}

async function readErrorMessage(response: Response): Promise<string> {
    try {
        const body = await response.json();

        if (typeof body?.detail === "string") {
            return body.detail;
        }
    } catch {
        // Body was not JSON; use the generic message below.
    }

    return `Something went wrong (error ${response.status}). Please try again.`;
}

export async function sendChatMessage(
    data: ChatRequest
): Promise<ChatResponse> {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);

    try {
        const response = await fetch(`${API_URL}/chat/`, {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify(data),
            signal: controller.signal
        });

        if (!response.ok) {
            throw new Error(await readErrorMessage(response));
        }

        return await response.json();
    } catch (error) {
        if (error instanceof DOMException && error.name === "AbortError") {
            throw new Error(
                "The server took too long to respond. Please try again."
            );
        }

        if (error instanceof TypeError) {
            throw new Error(
                "Could not reach the server. Please check your connection and try again."
            );
        }

        throw error;
    } finally {
        clearTimeout(timer);
    }
}
