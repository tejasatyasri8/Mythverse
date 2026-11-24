"use client";

import { useEffect, useState } from "react";

export default function LoadingBubble() {
    const [slow, setSlow] = useState(false);

    // After 8s, explain the delay (free hosting puts the server to sleep when idle)
    useEffect(() => {
        const timer = setTimeout(() => setSlow(true), 8000);
        return () => clearTimeout(timer);
    }, []);

    return (
        <div className="flex justify-start my-3">
            <div className="bg-gray-200 text-black p-4 rounded-2xl max-w-[80%]">
                MythVerse is thinking...

                {slow && (
                    <p className="mt-1 text-sm text-gray-600">
                        The server may be waking up, so the first reply can take up to a minute.
                    </p>
                )}
            </div>
        </div>
    );
}
