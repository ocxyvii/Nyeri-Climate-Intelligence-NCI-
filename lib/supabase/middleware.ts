import { createServerClient } from "@supabase/ssr";
import { NextResponse, type NextRequest } from "next/server";
import { getSupabasePublicConfig, isSupabaseConfigured } from "@/lib/env";

/**
 * Refresh the Supabase session cookie on navigation.
 *
 * Server Components cannot set cookies, so without this the access token
 * expires and a signed-in user silently becomes anonymous. The anon key is
 * used here; authorisation remains enforced by RLS.
 */
export async function updateSession(request: NextRequest) {
  let response = NextResponse.next({ request });
  const requestId = request.headers.get("x-request-id") ?? crypto.randomUUID();
  response.headers.set("x-request-id", requestId);
  if (request.nextUrl.pathname.startsWith("/admin")) {
    console.info(
      JSON.stringify({
        event: "page_request",
        request_id: requestId,
        path: request.nextUrl.pathname,
        service: "nci-web",
      }),
    );
  }
  if (!isSupabaseConfigured()) return response;

  try {
    const { url, anonKey } = getSupabasePublicConfig();
    const supabase = createServerClient(url, anonKey, {
      cookies: {
        getAll() {
          return request.cookies.getAll();
        },
        setAll(cookiesToSet) {
          for (const { name, value, options } of cookiesToSet) {
            request.cookies.set(name, value);
            response.cookies.set(name, value, options);
          }
        },
      },
    });

    // getUser validates the JWT with the Auth server and triggers a refresh
    // when needed. getSession alone is not trusted server-side.
    await supabase.auth.getUser();
  } catch (error) {
    // A Supabase outage must not take the public site down. The request
    // continues as an anonymous visitor; route handlers still enforce access.
    console.warn("[nci:supabase] session refresh skipped", error instanceof Error ? error.name : "error");
  }

  return response;
}
