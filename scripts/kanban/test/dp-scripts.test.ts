// The two routes that hand a decision page's request to one of bfb's scripts, on a
// real server with stand-in scripts and a scratch page folder.
//   bun test ~/.claude/scripts/kanban/test/dp-scripts.test.ts
import { afterAll, beforeAll, expect, test } from "bun:test";
import fs from "node:fs";
import net from "node:net";
import os from "node:os";
import path from "node:path";

const root = fs.mkdtempSync(path.join(os.tmpdir(), "dpscripts-"));
let base = "";
let server: ReturnType<typeof Bun.spawn>;

// Says back what it was given. {"exit": 1} fails, {"mute": true} says nothing.
const STAND_IN = `import json, sys
ask = json.loads(sys.stdin.read())
if not ask.get("mute"):
    print(json.dumps({"got": ask}))
sys.exit(ask.get("exit", 0))
`;

const freePort = () => new Promise<number>((done) => {
  const s = net.createServer().listen(0, "127.0.0.1", () => { const { port } = s.address() as net.AddressInfo; s.close(() => done(port)); });
});

beforeAll(async () => {
  fs.mkdirSync(path.join(root, "assets/decision-pages/pg"), { recursive: true });
  fs.mkdirSync(path.join(root, "kanban"));
  fs.writeFileSync(path.join(root, "assets/decision-pages/pg/config.json"), "{}");
  fs.writeFileSync(path.join(root, "stand-in.py"), STAND_IN);
  const port = await freePort();
  base = `http://127.0.0.1:${port}`;
  const file = path.join(root, "stand-in.py");
  server = Bun.spawn(["bun", path.join(import.meta.dir, "../server.ts"), "--port", String(port)],
    { env: { ...process.env, KANBAN_ROOT: path.join(root, "kanban"), BFB_HEAR: file, BFB_CAPTURES: file }, stdout: "ignore", stderr: "ignore" });
  for (let i = 0; i < 100; i++) {
    if (await fetch(base + "/favicon.ico").then((r) => r.ok, () => false)) return;
    await Bun.sleep(50);
  }
  throw new Error("the server did not start");
});
afterAll(() => { server.kill(); fs.rmSync(root, { recursive: true, force: true }); });

const post = (route: string, body: unknown, origin = base, slug = "pg") =>
  fetch(`${base}/api/${route}/${slug}`, { method: "POST", headers: { origin }, body: typeof body === "string" ? body : JSON.stringify(body) });

test("speech goes to the script as it came, and its answer comes back", async () => {
  const ask = { fields: [{ id: "a" }], text: "hello" };
  const r = await post("dp-hear", ask);
  expect(r.status).toBe(200);
  expect(await r.json()).toEqual({ got: ask });
});

test("a box's request is told which page folder it is for, whatever it says itself", async () => {
  const got = await (await post("dp-captures", { do: "list", root: "/etc" })).json();
  expect(got.got).toEqual({ do: "list", root: path.join(root, "assets/decision-pages/pg") });
});

test("a script that fails is a 400 with its own words, one that says nothing a 500", async () => {
  expect((await post("dp-hear", { exit: 1 })).status).toBe(400);
  const r = await post("dp-hear", { mute: true });
  expect([r.status, (await r.json()).code]).toEqual([500, "dp_failed"]);
});

test("another site, an unknown page and a request that is not one are refused", async () => {
  for (const route of ["dp-hear", "dp-captures"]) {
    expect((await post(route, {}, "http://evil.example")).status).toBe(403);
    expect((await post(route, {}, base, "nope")).status).toBe(404);
    expect((await post(route, "not json")).status).toBe(400);
  }
});
