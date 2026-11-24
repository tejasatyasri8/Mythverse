export interface SourceMetadata {
    religion?: string | null;
    book?: string | null;
    chapter?: number | string | null;
    verse?: number | string | null;
    reference?: string | null;
}

export interface Source {
    text: string;
    metadata: SourceMetadata;
    score?: number | null;
}

export interface Message {
    role: "user" | "assistant";
    content: string;
    sources?: Source[];
    isError?: boolean;
    isWelcome?: boolean;
}

// What the backend accepts as history (no sources / flags)
export interface HistoryMessage {
    role: "user" | "assistant";
    content: string;
}

export interface ChatRequest {
    message: string;
    session_id: string;

    mode?: "single" | "compare";

    // Single mode
    religion?: string;
    holy_book?: string;

    // Compare mode
    first_religion?: string;
    first_book?: string;
    second_religion?: string;
    second_book?: string;

    history?: HistoryMessage[];
}

export interface ChatResponse {
    reply: string;
    sources?: Source[];
}
