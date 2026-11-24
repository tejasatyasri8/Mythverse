"use client";

import { Source } from "../../types/chat";

interface Props {
    sources: Source[];
}

export default function SourceList({ sources }: Props) {
    if (!sources.length) return null;

    return (
        <details className="mt-4 text-sm">
            <summary className="cursor-pointer font-semibold text-gray-700">
                Sources ({sources.length})
            </summary>

            <ul className="mt-2 space-y-2">
                {sources.map((source, index) => (
                    <li
                        key={`${source.metadata.reference ?? "source"}-${index}`}
                        className="rounded-lg bg-white/70 p-3"
                    >
                        <div className="font-semibold text-gray-900">
                            {source.metadata.reference ?? source.metadata.book}
                        </div>

                        <p className="mt-1 whitespace-pre-line text-gray-700">
                            {source.text}
                        </p>
                    </li>
                ))}
            </ul>
        </details>
    );
}
