// Send the old production address securva-net.pages.dev to securva.net.
// Branch previews (<hash>.securva-net.pages.dev) are left alone.
export async function onRequest(context) {
  const url = new URL(context.request.url);
  if (url.hostname === "securva-net.pages.dev") {
    url.hostname = "securva.net";
    return Response.redirect(url.toString(), 301);
  }
  return context.next();
}
