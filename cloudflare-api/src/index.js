
import { DurableObject } from "cloudflare:workers";

const PORT = 8000;

// Allow the container to remain warm for 30 minutes after activity.
// Its filesystem is still not guaranteed to survive a platform restart.
const INACTIVITY_TIMEOUT_MS = 30 * 60 * 1000;

// These names must match the environment variables your Python code reads.
const CONTAINER_ENV_KEYS = [
    "DATABASE_URL",
    "POSTGRES_URL",
    "NEON_DATABASE_URL",
    "JWT_SECRET_KEY",
    "ALGORITHM",
    "CLIENT_ID",
    "GOOGLE_API_KEY",
    "GEMINI_API_KEY",
    "GROQ_API_KEY",
    "ALLOWED_ORIGINS",
    "PORT",
    "CHROMA_PATH",
    "SEED_VECTORS"
];

export class CodeRAGBackend extends DurableObject {

    starting;

    constructor(ctx, env) {
        super(ctx, env);

        const container = ctx.container;

        if (container?.running) {
            void ctx.blockConcurrencyWhile(() =>
                container.setInactivityTimeout(
                    INACTIVITY_TIMEOUT_MS
                )
            );
        }
    }

    async fetch(request) {
        try {
            // Make concurrent requests share the same startup process.
            this.starting ??= this.startAndWaitForPort().finally(() => {
                this.starting = undefined;
            });

            await this.starting;

            // Forward the original request to FastAPI.
            const url = new URL(request.url);

            url.protocol = "http:";
            url.host = "container";

            const forwardedRequest = new Request(url, request);

            forwardedRequest.headers.delete("host");

            return await this.ctx.container
                .getTcpPort(PORT)
                .fetch(forwardedRequest);

        } catch (error) {
            console.error("Container request failed:", error);

            return new Response(
                "Backend container failed to start or respond.",
                { status: 502 }
            );
        }
    }

    async startAndWaitForPort() {

        const container = this.ctx.container;

        if (!container) {
            throw new Error("Container binding is unavailable.");
        }

        if (!container.running) {

            // Pass Worker variables and secrets into the Python container.
            const containerEnv = {};

            for (const key of CONTAINER_ENV_KEYS) {
                const value = this.env[key];

                if (typeof value === "string" && value.length > 0) {
                    containerEnv[key] = value;
                }
            }

            containerEnv.PORT = String(PORT);
            containerEnv.CHROMA_PATH = "/tmp/vector_store";
            containerEnv.SEED_VECTORS = "/app/seed_vectors";

            container.start({
                image: container.images.base,
                instance: "standard-2",
                enableInternet: true,
                env: containerEnv
            });
        }

        await container.setInactivityTimeout(
            INACTIVITY_TIMEOUT_MS
        );

        // Wait until the FastAPI health endpoint is ready.
        const port = container.getTcpPort(PORT);

        let lastError;

        for (let attempt = 0; attempt < 100; attempt++) {

            try {
                const response = await port.fetch(
                    "http://container/health",
                    {
                        signal: AbortSignal.timeout(1000)
                    }
                );

                await response.body?.cancel();

                if (response.ok) {
                    console.log("FastAPI container is ready.");
                    return;
                }

                lastError = new Error(
                    `Health check returned ${response.status}`
                );

            } catch (error) {
                lastError = error;
            }

            await new Promise(resolve => setTimeout(resolve, 200));
        }

        throw new Error(
            "FastAPI container did not become ready.",
            { cause: lastError }
        );
    }
}

// All backend requests use one stable Container instance initially.
export default {
    async fetch(request, env) {

        const backend = env.BACKEND.getByName(
            "coderag-production"
        );

        return backend.fetch(request);
    }
};
