"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

type FieldOption = { value: string; label: string };
type Field = {
  name: string;
  label: string;
  options: FieldOption[];
  defaultValue?: string;
};

type AdminActionProps = {
  label: string;
  action: string;
  payload?: Record<string, unknown>;
  confirmText?: string;
  noteLabel?: string;
  noteRequired?: boolean;
  fields?: Field[];
  tone?: "default" | "primary" | "danger";
  disabled?: boolean;
  endpoint?: string;
  method?: "POST" | "PATCH";
  compact?: boolean;
};

async function post(endpoint: string, method: "POST" | "PATCH", body: Record<string, unknown>) {
  const response = await fetch(endpoint, {
    method,
    headers: { "content-type": "application/json" },
    body: JSON.stringify(body),
  });
  let data: Record<string, unknown> = {};
  try {
    data = (await response.json()) as Record<string, unknown>;
  } catch {
    data = {};
  }
  if (!response.ok) {
    const message =
      (typeof data.message === "string" && data.message) ||
      (typeof data.error === "string" && data.error) ||
      `HTTP ${response.status}`;
    throw new Error(message);
  }
  return data;
}

export function AdminAction({
  label,
  action,
  payload = {},
  confirmText,
  noteLabel,
  noteRequired = false,
  fields = [],
  tone = "default",
  disabled = false,
  endpoint = "/api/admin/operations",
  method = "POST",
  compact = false,
}: AdminActionProps) {
  const router = useRouter();
  const [note, setNote] = useState("");
  const [values, setValues] = useState<Record<string, string>>(
    Object.fromEntries(fields.map((field) => [field.name, field.defaultValue ?? field.options[0]?.value ?? ""])),
  );
  const [state, setState] = useState<"idle" | "working" | "done" | "error">("idle");
  const [message, setMessage] = useState("");

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (confirmText && !window.confirm(confirmText)) return;
    if (noteRequired && note.trim().length < 3) {
      setState("error");
      setMessage(`${noteLabel ?? "A note"} is required (at least 3 characters).`);
      return;
    }
    setState("working");
    setMessage("");
    try {
      await post(endpoint, method, {
        action,
        ...payload,
        ...values,
        ...(note.trim() ? { note: note.trim() } : {}),
      });
      setState("done");
      setMessage("Completed. The view has been refreshed with stored state.");
      setNote("");
      router.refresh();
    } catch (error) {
      setState("error");
      setMessage(error instanceof Error ? error.message : "The action failed.");
    }
  }

  const toneClass =
    tone === "primary"
      ? "btn btn-primary"
      : tone === "danger"
        ? "btn border-danger/60 text-danger hover:bg-danger/10"
        : "btn";

  return (
    <form onSubmit={submit} className={compact ? "inline-flex flex-wrap items-center gap-1.5" : "space-y-2"}>
      {fields.map((field) => (
        <label key={field.name} className="block text-[10.5px] text-ink-soft">
          <span className="data-label block">{field.label}</span>
          <select
            name={field.name}
            value={values[field.name]}
            onChange={(event) => setValues((current) => ({ ...current, [field.name]: event.target.value }))}
            className="field mt-1 w-full"
          >
            {field.options.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
        </label>
      ))}
      {noteLabel ? (
        <label className="block text-[10.5px] text-ink-soft">
          <span className="data-label block">
            {noteLabel}
            {noteRequired ? " (required)" : " (optional)"}
          </span>
          <textarea
            value={note}
            onChange={(event) => setNote(event.target.value)}
            rows={2}
            maxLength={1000}
            className="field mt-1 w-full"
            placeholder={noteRequired ? "Record the reason for this decision." : "Optional note, stored in the audit log."}
          />
        </label>
      ) : null}
      <button type="submit" className={toneClass} disabled={disabled || state === "working"}>
        {state === "working" ? "Working…" : label}
      </button>
      {message ? (
        <p
          role="status"
          className={`w-full text-[11px] leading-relaxed ${
            state === "error" ? "text-danger" : state === "done" ? "text-positive" : "text-ink-soft"
          }`}
        >
          {message}
        </p>
      ) : null}
    </form>
  );
}

export function SettingEditor({
  settingKey,
  value,
}: {
  settingKey: string;
  value: unknown;
}) {
  const router = useRouter();
  const isBoolean = typeof value === "boolean";
  const isString = typeof value === "string";
  const [text, setText] = useState(
    isBoolean ? String(value) : isString ? value : JSON.stringify(value, null, 2),
  );
  const [state, setState] = useState<"idle" | "working" | "done" | "error">("idle");
  const [message, setMessage] = useState("");

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setState("working");
    setMessage("");
    let parsed: unknown = text;
    if (!isBoolean && !isString) {
      try {
        parsed = JSON.parse(text);
      } catch {
        setState("error");
        setMessage("This setting must be valid JSON.");
        return;
      }
    }
    if (isBoolean) parsed = text === "true";
    try {
      await post("/api/admin/settings", "PATCH", { key: settingKey, value: parsed });
      setState("done");
      setMessage("Saved and audited.");
      router.refresh();
    } catch (error) {
      setState("error");
      setMessage(error instanceof Error ? error.message : "The setting was not saved.");
    }
  }

  return (
    <form onSubmit={submit} className="space-y-2">
      {isBoolean ? (
        <select value={text} onChange={(event) => setText(event.target.value)} className="field w-full">
          <option value="true">true</option>
          <option value="false">false</option>
        </select>
      ) : isString ? (
        <input value={text} onChange={(event) => setText(event.target.value)} className="field w-full" />
      ) : (
        <textarea
          value={text}
          onChange={(event) => setText(event.target.value)}
          rows={Math.min(10, Math.max(3, text.split("\n").length + 1))}
          className="field w-full font-mono text-[11px]"
          spellCheck={false}
        />
      )}
      <div className="flex flex-wrap items-center gap-2">
        <button type="submit" className="btn" disabled={state === "working"}>
          {state === "working" ? "Saving…" : "Save setting"}
        </button>
        {message ? (
          <span className={`text-[11px] ${state === "error" ? "text-danger" : "text-positive"}`}>{message}</span>
        ) : null}
      </div>
    </form>
  );
}

export function UserAdmin({
  user,
  roles,
}: {
  user: {
    id: string;
    email: string | null;
    role: string | null;
    is_active: boolean;
    has_profile: boolean;
  };
  roles: Array<{ value: string; label: string }>;
}) {
  const router = useRouter();
  const [role, setRole] = useState(user.role ?? "member");
  const [active, setActive] = useState(user.is_active);
  const [reason, setReason] = useState("");
  const [state, setState] = useState<"idle" | "working" | "done" | "error">("idle");
  const [message, setMessage] = useState("");

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!active && reason.trim().length < 3) {
      setState("error");
      setMessage("A suspension reason is required.");
      return;
    }
    setState("working");
    setMessage("");
    try {
      await post("/api/admin/users", "POST", {
        action: "update",
        userId: user.id,
        role,
        isActive: active,
        ...(active ? {} : { reason: reason.trim() }),
      });
      setState("done");
      setMessage("Saved and audited.");
      router.refresh();
    } catch (error) {
      setState("error");
      setMessage(error instanceof Error ? error.message : "The account was not updated.");
    }
  }

  return (
    <form onSubmit={submit} className="space-y-2">
      <div className="flex flex-wrap items-end gap-2">
        <label className="text-[10.5px] text-ink-soft">
          <span className="data-label block">Role</span>
          <select value={role} onChange={(event) => setRole(event.target.value)} className="field mt-1">
            {roles.map((item) => (
              <option key={item.value} value={item.value}>
                {item.label}
              </option>
            ))}
          </select>
        </label>
        <label className="flex items-center gap-2 pb-2 text-[11.5px] text-ink">
          <input type="checkbox" checked={active} onChange={(event) => setActive(event.target.checked)} />
          Active
        </label>
        <button type="submit" className="btn" disabled={state === "working"}>
          {state === "working" ? "Saving…" : "Apply"}
        </button>
      </div>
      {!active ? (
        <input
          value={reason}
          onChange={(event) => setReason(event.target.value)}
          placeholder="Reason for suspension (required, audited)"
          maxLength={500}
          className="field w-full"
        />
      ) : null}
      {message ? (
        <p className={`text-[11px] ${state === "error" ? "text-danger" : "text-positive"}`}>{message}</p>
      ) : null}
    </form>
  );
}

export function InviteAdmin({ roles }: { roles: Array<{ value: string; label: string }> }) {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [role, setRole] = useState("member");
  const [state, setState] = useState<"idle" | "working" | "done" | "error">("idle");
  const [message, setMessage] = useState("");

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setState("working");
    setMessage("");
    try {
      await post("/api/admin/users", "POST", { action: "invite", email, role });
      setState("done");
      setMessage("Invitation created. Supabase Auth sends the email; the profile is recorded now.");
      setEmail("");
      router.refresh();
    } catch (error) {
      setState("error");
      setMessage(error instanceof Error ? error.message : "The invitation failed.");
    }
  }

  return (
    <form onSubmit={submit} className="space-y-2">
      <div className="grid gap-2 sm:grid-cols-[1.5fr_1fr_auto] sm:items-end">
        <label className="text-[10.5px] text-ink-soft">
          <span className="data-label block">Email address</span>
          <input
            type="email"
            required
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            className="field mt-1 w-full"
            placeholder="name@organisation.org"
          />
        </label>
        <label className="text-[10.5px] text-ink-soft">
          <span className="data-label block">Role</span>
          <select value={role} onChange={(event) => setRole(event.target.value)} className="field mt-1 w-full">
            {roles.map((item) => (
              <option key={item.value} value={item.value}>
                {item.label}
              </option>
            ))}
          </select>
        </label>
        <button type="submit" className="btn btn-primary" disabled={state === "working"}>
          {state === "working" ? "Sending…" : "Invite"}
        </button>
      </div>
      {message ? (
        <p className={`text-[11px] ${state === "error" ? "text-danger" : "text-positive"}`}>{message}</p>
      ) : null}
    </form>
  );
}

export function SearchBox({ label = "Search" }: { label?: string }) {
  const [value, setValue] = useState("");
  return (
    <label className="block text-[10.5px] text-ink-soft">
      <span className="data-label block">{label}</span>
      <input
        value={value}
        onChange={(event) => setValue(event.target.value)}
        className="field mt-1 w-full"
        placeholder="Filter the table below"
      />
      <input type="hidden" name="q" value={value} />
      <span className="sr-only">{value}</span>
    </label>
  );
}
