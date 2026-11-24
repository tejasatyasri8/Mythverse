"use client";

import { useEffect, useRef } from "react";

import { Message } from "../../types/chat";
import MessageBubble from "./MessageBubble";
import LoadingBubble from "./loadingbubble";

interface Props {
    messages: Message[];
    loading: boolean;
}

export default function ChatMessages({ messages, loading }: Props) {
    const bottomRef = useRef<HTMLDivElement>(null);

    // Keep the newest message (or the "thinking" bubble) in view
    useEffect(() => {
        bottomRef.current?.scrollIntoView({ behavior: "smooth" });
    }, [messages, loading]);

    return (
        <div className="flex-1 overflow-y-auto p-5">
            {messages.map((message, index) => (
                <MessageBubble
                    key={index}
                    role={message.role}
                    content={message.content}
                    sources={message.sources}
                    isError={message.isError}
                />
            ))}

            {loading && <LoadingBubble />}

            <div ref={bottomRef} />
        </div>
    );
}
