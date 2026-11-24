"use client";

import Markdown from "react-markdown";

import { Source } from "../../types/chat";
import SourceList from "./SourceList";

interface Props {
    role: string;
    content: string;
    sources?: Source[];
    isError?: boolean;
}

export default function MessageBubble({
    role,
    content,
    sources,
    isError
}: Props) {
    const isUser = role === "user";

    if (isUser) {
        return (
            <div className="flex justify-end my-3">
                <div className="bg-blue-800 text-white p-4 rounded-2xl max-w-xl whitespace-pre-wrap">
                    {content}
                </div>
            </div>
        );
    }

    return (
        <div className="flex justify-start my-3">
            <div
                className={
                    isError
                        ? "bg-red-100 text-red-900 p-5 rounded-2xl max-w-xl"
                        : "bg-gray-200 text-gray-900 p-5 rounded-2xl max-w-xl"
                }
            >
                <Markdown
                    components={{
                        h1: ({ children }) => (
                            <div className="text-lg font-bold text-yellow-700 mt-4 mb-2">
                                {children}
                            </div>
                        ),
                        h2: ({ children }) => (
                            <div className="text-lg font-bold text-yellow-700 mt-4 mb-2">
                                {children}
                            </div>
                        ),
                        h3: ({ children }) => (
                            <div className="font-bold text-yellow-700 mt-3 mb-1">
                                {children}
                            </div>
                        ),
                        p: ({ children }) => (
                            <p className="leading-relaxed mb-3 last:mb-0">
                                {children}
                            </p>
                        ),
                        ul: ({ children }) => (
                            <ul className="ml-5 list-disc mb-3">{children}</ul>
                        ),
                        ol: ({ children }) => (
                            <ol className="ml-5 list-decimal mb-3">{children}</ol>
                        ),
                        strong: ({ children }) => (
                            <strong className="font-semibold">{children}</strong>
                        )
                    }}
                >
                    {content}
                </Markdown>

                {sources && sources.length > 0 && (
                    <SourceList sources={sources} />
                )}
            </div>
        </div>
    );
}
