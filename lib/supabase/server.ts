import { cookies } from "next/headers";
import { createServerClient } from "@supabase/ssr";
import { getSupabasePublicConfig } from "@/lib/env";

/**
 * Server-side Supabase client that carries the signed-in user's session.
 * Authorisation is still enforced by Row Level Security in PostgreSQL; this
 * client never uses the service-role key.
 */
export async function createSupabaseServerClient() {
  const cookieStore = await cookies();
  const { url, anonKey } = getSupabasePublicConfig();

  return createServerClient(url, anonKey, {
    cookies: {
      getAll() {
        return cookieStore.getAll();
      },
      setAll(cookiesToSet) {
        try {
          for (const { name, value, options } of cookiesToSet) {
            cookieStore.set(name, value, options);
          }
        } catch {
          // Called from a Server Component: cookies are read-only. Vercel
          // Services cannot run Next.js Edge middleware, so automatic session
          // refresh is unavailable there; the browser client refreshes the
          // session and admin pages re-check it on each request.
        }
      },
    },
  });
}
