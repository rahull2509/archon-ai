import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";
import { clerkMiddleware, createRouteMatcher } from "@clerk/nextjs/server";

const isProtectedRoute = createRouteMatcher([
  "/dashboard(.*)",
  "/projects(.*)",
  "/studio(.*)",
  "/settings(.*)",
  "/onboarding(.*)",
  "/invitations(.*)",
  "/admin(.*)",
]);

const hasClerkKey = Boolean(process.env.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY?.trim());
const isDemoAuthEnabled = !hasClerkKey && process.env.NEXT_PUBLIC_DEMO_AUTH_ENABLED === "true";

const protectedHandler = hasClerkKey
  ? clerkMiddleware(async (auth, req) => {
      if (isProtectedRoute(req)) {
        await auth.protect();
      }
    })
  : (req: NextRequest) => {
      if (isProtectedRoute(req)) {
        if (isDemoAuthEnabled && req.cookies.get("archon_demo_token")?.value) {
          return NextResponse.next();
        }
        // Fail closed when unauthenticated: redirect protected routes to /sign-in.
        return NextResponse.redirect(new URL("/sign-in", req.url));
      }
      return NextResponse.next();
    };

export default protectedHandler;

export const config = {
  matcher: [
    "/((?!_next|[^?]*\\.(?:html?|css|js(?!on)|jpe?g|webp|png|gif|svg|ttf|woff2?|ico|csv|docx?|xlsx?|zip|webmanifest)).*)",
    "/(api|trpc)(.*)",
  ],
};
