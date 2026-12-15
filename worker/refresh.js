// Cloudflare Worker: lets visitors of the Beatty sire lots page start a fresh check.
//
// It keeps the GitHub key private (stored in Cloudflare as the secret GITHUB_TOKEN) and
// starts the "Update Beatty sire lots" workflow at most once every 15 minutes, counting
// the scheduled runs too, so nobody can flood the sale sites.
//
//   GET  /status   -> the latest run: whether it's running and when it started
//   POST /refresh  -> starts a run, or says why not (one is running, or one ran recently)

const OWNER = "ospaight1";
const REPO = "beatty-sire-tracker";
const WORKFLOW = "update.yml";
const PAGE_ORIGIN = "https://ospaight1.github.io";
const MINUTES_BETWEEN_RUNS = 15;

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const headers = {
      "Access-Control-Allow-Origin": PAGE_ORIGIN,
      "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
      "Access-Control-Max-Age": "86400",
      "Cache-Control": "no-store",
      "Content-Type": "application/json",
      "Vary": "Origin",
    };
    const reply = (body, status = 200) =>
      new Response(JSON.stringify(body), { status, headers });

    if (request.method === "OPTIONS") return new Response(null, { status: 204, headers });
    if (!env.GITHUB_TOKEN) {
      return reply({ status: "error", message: "The relay doesn't have its GitHub key yet." }, 500);
    }

    const github = (path, init = {}) =>
      fetch(`https://api.github.com/repos/${OWNER}/${REPO}${path}`, {
        ...init,
        headers: {
          Authorization: `Bearer ${env.GITHUB_TOKEN}`,
          Accept: "application/vnd.github+json",
          "X-GitHub-Api-Version": "2022-11-28",
          "User-Agent": "beatty-sire-tracker-relay",
          ...(init.headers || {}),
        },
      });

    async function recentRuns() {
      const r = await github(`/actions/workflows/${WORKFLOW}/runs?per_page=5`);
      if (!r.ok) throw new Error(`GitHub answered ${r.status}`);
      const data = await r.json();
      return data.workflow_runs || [];
    }

    const describe = (run) => run && {
      status: run.status,            // queued, in_progress, completed, ...
      conclusion: run.conclusion,    // success, failure, cancelled, ... (when completed)
      created_at: run.created_at,
      updated_at: run.updated_at,
    };

    try {
      if (url.pathname === "/status" && request.method === "GET") {
        const runs = await recentRuns();
        const active = runs.find((r) => r.status !== "completed");
        return reply({ status: active ? "running" : "idle", run: describe(active || runs[0]) });
      }

      if (url.pathname === "/refresh" && request.method === "POST") {
        const origin = request.headers.get("Origin");
        if (origin && origin !== PAGE_ORIGIN) {
          return reply({ status: "error", message: "Not allowed from this site." }, 403);
        }
        const runs = await recentRuns();
        const active = runs.find((r) => r.status !== "completed");
        if (active) return reply({ status: "running", run: describe(active) });

        const last = runs[0];
        if (last) {
          const nextAllowed = new Date(Date.parse(last.created_at) + MINUTES_BETWEEN_RUNS * 60000);
          if (nextAllowed > new Date()) {
            return reply({ status: "wait", next_allowed_at: nextAllowed.toISOString(), run: describe(last) });
          }
        }

        const started = new Date().toISOString();
        const d = await github(`/actions/workflows/${WORKFLOW}/dispatches`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ ref: "main" }),
        });
        if (d.status !== 204) {
          return reply({ status: "error", message: `GitHub answered ${d.status}` }, 502);
        }
        return reply({ status: "started", started_at: started });
      }

      return reply({ status: "error", message: "Not found." }, 404);
    } catch (e) {
      return reply({ status: "error", message: String((e && e.message) || e) }, 502);
    }
  },
};
