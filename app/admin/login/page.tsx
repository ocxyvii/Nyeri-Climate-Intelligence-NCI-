"use client";

import Link from "next/link";
import { useState } from "react";

import { createSupabaseBrowserClient } from "@/lib/supabase/client";

export default function AdminLoginPage() {
  const [email, setEmail] = useState("");
  const [state, setState] = useState<"idle" | "sending" | "sent" | "error">("idle");
  const [message, setMessage] = useState("");

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setState("sending");
    setMessage("");
    try {
      const supabase = createSupabaseBrowserClient();
      const { error } = await supabase.auth.signInWithOtp({
        email: email.trim(),
        options: {
          emailRedirectTo: `${window.location.origin}/auth/callback?next=/admin`,
          shouldCreateUser: false,
        },
      });
      if (error) {
        setState("error");
        const rateLimited = error.status === 429 || /rate limit/i.test(error.message);
        const notInvited = /signups not allowed/i.test(error.message);
        setMessage(
          rateLimited
            ? "A link was requested for this address recently. Wait about a minute, then try again."
            : notInvited
              ? "This address has no NCI account. An administrator must invite it first."
              : "The sign-in link could not be requested. Check the email and the Supabase Auth configuration.",
        );
        return;
      }
      setState("sent");
      setMessage("If the address belongs to an authorised account, a sign-in link has been sent.");
    } catch {
      setState("error");
      setMessage("Supabase Auth is not configured for this deployment.");
    }
  }

  return (
    <div className="mx-auto max-w-md">
      <p className="eyebrow">Restricted workspace</p>
      <h1 className="mt-2 text-[26px] font-medium leading-tight tracking-[-0.02em] text-ink">
        Administrator sign-in
      </h1>
      <p className="mt-2 text-[13px] leading-relaxed text-ink-soft">
        NCI uses Supabase Auth with email links. Authorisation is checked against your NCI profile on the server;
        holding a link is not sufficient, and no account is created by this form.
      </p>

      <form onSubmit={submit} className="mt-6 space-y-3 border border-rule bg-paper-raised p-5">
        <label htmlFor="admin-email" className="data-label block">
          Email address
        </label>
        <input
          id="admin-email"
          type="email"
          autoComplete="email"
          required
          value={email}
          disabled={state === "sending"}
          onChange={(event) => {
            setEmail(event.target.value);
            setState("idle");
            setMessage("");
          }}
          className="w-full border border-rule bg-paper px-3 py-2 text-[13px] text-ink outline-none focus:border-brand"
          placeholder="name@organisation.org"
        />
        <button type="submit" className="btn w-full" disabled={state === "sending"}>
          {state === "sending" ? "Requesting link…" : state === "sent" ? "Send another link" : "Email me a sign-in link"}
        </button>
        {message ? (
          <p
            role={state === "error" ? "alert" : "status"}
            className={`text-[12px] leading-relaxed ${state === "error" ? "text-danger" : "text-ink-soft"}`}
          >
            {message}
          </p>
        ) : null}
      </form>

      <p className="mt-4 text-[11.5px] leading-relaxed text-ink-faint">
        Administrators must hold the <span className="font-mono">system_admin</span> role and an active profile.
        Account deactivation and role changes are audited. Multi-factor authentication is not implemented in this
        application; enable it in the Supabase Auth settings before institutional deployment.
      </p>
      <Link href="/" className="mt-4 inline-block font-mono text-[11px] uppercase tracking-[0.08em] text-brand underline underline-offset-2">
        Return to the public site
      </Link>
    </div>
  );
}
