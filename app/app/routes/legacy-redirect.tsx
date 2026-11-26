import { redirect, type LoaderFunctionArgs } from "react-router";
import { resolveLegacyRedirectTarget } from "~/lib/legacy-redirect-helpers";

export async function loader({ request }: LoaderFunctionArgs) {
  const url = new URL(request.url);
  return redirect(resolveLegacyRedirectTarget(url.pathname, url.search), 302);
}

export default function LegacyRedirectRoute() {
  return null;
}
