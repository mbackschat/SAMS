import { spawn } from "node:child_process"
import { createInterface } from "node:readline"
import { fileURLToPath } from "node:url"

const setup = fileURLToPath(new URL("../plugins/sams/skills/sams-setup/scripts/setup.py", import.meta.url))

// Only the owning adapter can stop and replace its child. Python holds every
// writer lock until it has verified the replacement or the original software.
export async function upgrade(root, watch, session, owns) {
  const { generation, id } = watch
  if (!generation || watch.upgrading || watch.pending || !owns()) throw new Error("SAMS watcher busy or changed")
  watch.upgrading = true
  const job = spawn("python3", ["-ISB", setup, "upgrade", root, id, "--if-watcher", generation],
    { timeout: 60000, env: { HOME: process.env.HOME, PATH: process.env.PATH, SAMS_SESSION_ID: session } })
  let error = "", result, verified = false, resumed = false
  job.stderr.on("data", data => { error = (error + data).slice(-1024) })
  job.stdin.on("error", () => {})
  const closed = new Promise(resolve => {
    job.on("error", err => { error = err.message })
    job.once("close", resolve)
  })
  try {
    for await (const line of createInterface({ input: job.stdout })) {
      if (line === "PAUSE\t" + generation && !watch.paused && !watch.pending && owns()) {
        await watch.pause()
        if (owns()) job.stdin.end(generation + "\n")
        else job.stdin.end()
      } else if (line === "RESTORED\t" + generation) {
        result = "ROLLED_BACK"
      } else if (line.startsWith("UPGRADED\t")) {
        result = "UPGRADED"
      } else if (line.startsWith("RESUMED\t")) {
        resumed = line.split("\t").slice(1).includes(id)
      } else if (line.startsWith("VERIFIED\t")) {
        verified = true
      } else if (line.startsWith("CURRENT\t")) {
        result = "CURRENT"
      } else if (line.startsWith("PAUSE\t")) {
        job.stdin.end()
      }
    }
    const code = await closed
    if (!owns()) throw new Error("SAMS session changed or stopped during upgrade")
    if (code === 0 && result === "CURRENT" && !watch.paused) return result
    if (code === 0 && result === "UPGRADED" && verified && resumed && !watch.paused) return "RESUMED"
    if (watch.paused && ((code === 0 && result === "UPGRADED" && verified) || result === "ROLLED_BACK")) {
      return result
    }
    throw new Error(error.trim() || "Unverified SAMS upgrade. Check software and monitoring.")
  } finally {
    job.stdin.end()
    watch.upgrading = false
  }
}
