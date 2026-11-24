"use client";

import { useState } from "react";
import { ChatRequest, Message } from "../types/chat";
import { sendChatMessage } from "../services/api";

interface Scripture {
    religion?: {
        name?: string;
    } | string;

    book?: {
        name?: string;
    } | string;
}

const WELCOME_MESSAGE: Message = {
    role: "assistant",
    content: "Welcome to MythVerse 🙏 Ask anything about scriptures.",
    isWelcome: true
};

const MAX_HISTORY_MESSAGES = 6;

function getName(value: any): string | undefined {
    if (!value) return undefined;

    if (typeof value === "string") {
        return value;
    }

    return value.name;
}

export default function useChat(
    mode?: string,
    religion?: any,
    book?: any,
    firstScripture?: Scripture | null,
    secondScripture?: Scripture | null
) {
    const [messages, setMessages] = useState<Message[]>([WELCOME_MESSAGE]);

    const [loading, setLoading] = useState(false);

    const [sessionId, setSessionId] = useState(
        () => crypto.randomUUID()
    );

    function resetChat() {
        setMessages([WELCOME_MESSAGE]);
        setSessionId(crypto.randomUUID());
        setLoading(false);
    }

    async function sendMessage(text: string) {
        // Ignore sends while a reply is still on its way
        if (loading) return;

        const userMessage: Message = {
            role: "user",
            content: text
        };

        // The welcome text and error bubbles are UI only: never send them to the model.
        // Only role + content go to the backend (it rejects anything else it does not know).
        const history = messages
            .filter(message => !message.isWelcome && !message.isError)
            .slice(-MAX_HISTORY_MESSAGES)
            .map(({ role, content }) => ({ role, content }));

        setMessages(prev => [...prev, userMessage]);

        setLoading(true);

        try {
            const requestData: ChatRequest = {
                message: text,
                session_id: sessionId,
                mode: mode === "compare" ? "compare" : "single",
                history
            };

            if (mode === "single") {
                requestData.religion = getName(religion);
                requestData.holy_book = getName(book);
            }

            if (mode === "compare") {
                requestData.first_religion =
                    getName(firstScripture?.religion);

                requestData.first_book =
                    getName(firstScripture?.book);

                requestData.second_religion =
                    getName(secondScripture?.religion);

                requestData.second_book =
                    getName(secondScripture?.book);
            }

            const data = await sendChatMessage(requestData);

            setMessages(prev => [
                ...prev,
                {
                    role: "assistant",
                    content: data.reply,
                    sources: data.sources ?? []
                }
            ]);

        } catch (error) {

            setMessages(prev => [
                ...prev,
                {
                    role: "assistant",
                    content:
                        error instanceof Error
                            ? error.message
                            : "Something went wrong. Please try again.",
                    isError: true
                }
            ]);

        } finally {
            setLoading(false);
        }
    }

    return {
        messages,
        loading,
        sendMessage,
        resetChat
    };
}
