"use client";

import { useState } from "react";

interface Props {
    onSend: (text: string) => void;
    disabled?: boolean;
}

export default function ChatInput({ onSend, disabled = false }: Props) {
    const [text, setText] = useState("");

    function send() {
        if (disabled || !text.trim()) return;

        onSend(text.trim());
        setText("");
    }

    return (
        <div className="flex gap-3 p-4 border-t">
            <input
                value={text}
                maxLength={1000}
                onChange={e => setText(e.target.value)}
                onKeyDown={e => {
                    // isComposing: don't send while an IME is still choosing characters
                    if (e.key === "Enter" && !e.nativeEvent.isComposing) {
                        send();
                    }
                }}
                placeholder="Ask about scriptures..."
                className="flex-1 border border-gray-600 rounded-xl p-3 bg-gray-300 text-black placeholder-gray-700"
            />

            <button
                onClick={send}
                disabled={disabled || !text.trim()}
                className="bg-black text-white px-6 rounded-xl disabled:opacity-50 disabled:cursor-not-allowed"
            >
                Send
            </button>
        </div>
    );
}
