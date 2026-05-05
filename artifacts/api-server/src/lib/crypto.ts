import crypto from "node:crypto";

const SECRET = process.env["SESSION_SECRET"];

if (!SECRET) {
  throw new Error(
    "SESSION_SECRET must be set; it is used to derive the key encryption key.",
  );
}

// Derive a stable 32-byte AES key from SESSION_SECRET via HKDF.
const KEY = Buffer.from(
  crypto.hkdfSync(
    "sha256",
    Buffer.from(SECRET, "utf8"),
    Buffer.alloc(0),
    Buffer.from("cantex-swap:account-key:v1", "utf8"),
    32,
  ),
);

/**
 * Encrypt a sensitive string (Cantex private key) with AES-256-GCM.
 * Output format: base64(iv) ":" base64(authTag) ":" base64(ciphertext)
 */
export function encryptSecret(plaintext: string): string {
  const iv = crypto.randomBytes(12);
  const cipher = crypto.createCipheriv("aes-256-gcm", KEY, iv);
  const ct = Buffer.concat([cipher.update(plaintext, "utf8"), cipher.final()]);
  const tag = cipher.getAuthTag();
  return `${iv.toString("base64")}:${tag.toString("base64")}:${ct.toString("base64")}`;
}

export function decryptSecret(blob: string): string {
  const parts = blob.split(":");
  if (parts.length !== 3) {
    throw new Error("Invalid encrypted secret format");
  }
  const [ivB64, tagB64, ctB64] = parts;
  if (!ivB64 || !tagB64 || !ctB64) {
    throw new Error("Invalid encrypted secret format");
  }
  const iv = Buffer.from(ivB64, "base64");
  const tag = Buffer.from(tagB64, "base64");
  const ct = Buffer.from(ctB64, "base64");
  const decipher = crypto.createDecipheriv("aes-256-gcm", KEY, iv);
  decipher.setAuthTag(tag);
  const pt = Buffer.concat([decipher.update(ct), decipher.final()]);
  return pt.toString("utf8");
}
