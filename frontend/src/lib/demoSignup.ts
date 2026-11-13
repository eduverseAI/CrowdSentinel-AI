interface DemoCommitteeSignupResponse {
  user_id: string;
  email: string;
  role: "committee";
  venue_id: string;
  message: string;
}

const apiUrl = (import.meta.env.VITE_API_URL || "http://127.0.0.1:8000").replace(
  /\/+$/,
  "",
);

async function describeConnectionFailure(): Promise<string> {
  try {
    const healthResponse = await fetch(`${apiUrl}/health`);
    if (healthResponse.ok) {
      return `The backend at ${apiUrl} is reachable, but the signup request was blocked by a CORS or network policy.`;
    }

    return `The backend at ${apiUrl} returned HTTP ${healthResponse.status} for its health check.`;
  } catch {
    return `The backend at ${apiUrl} could not be reached. It may be unavailable, or CORS/network policy may be blocking the browser request.`;
  }
}

export async function registerDemoCommittee(
  fullName: string,
  email: string,
  password: string,
): Promise<DemoCommitteeSignupResponse> {
  let response: Response;
  try {
    response = await fetch(`${apiUrl}/auth/demo-committee-signup`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        full_name: fullName,
        email,
        password,
      }),
    });
  } catch (error) {
    if (error instanceof TypeError) {
      throw new Error(await describeConnectionFailure());
    }
    throw error;
  }

  let responseText: string;
  try {
    responseText = await response.text();
  } catch (error) {
    if (error instanceof TypeError) {
      throw new Error(await describeConnectionFailure());
    }
    throw error;
  }

  let result: unknown = null;
  if (responseText) {
    try {
      result = JSON.parse(responseText);
    } catch {
      result = responseText;
    }
  }

  if (!response.ok) {
    let detail = "The backend did not provide additional details.";
    if (typeof result === "string" && result.trim()) {
      detail = result.trim();
    } else if (typeof result === "object" && result !== null && "detail" in result) {
      if (typeof result.detail === "string") {
        detail = result.detail;
      } else if (Array.isArray(result.detail)) {
        detail = result.detail
          .map((item) =>
            typeof item === "object" &&
            item !== null &&
            "msg" in item &&
            typeof item.msg === "string"
              ? item.msg
              : null,
          )
          .filter((message): message is string => message !== null)
          .join(" ");
        if (!detail) detail = "The backend rejected the submitted registration data.";
      }
    }

    let category = "Committee registration failed";
    if (response.status === 401 || response.status === 403) {
      category = "Authentication or authorization error";
    } else if (response.status === 502 || response.status === 503) {
      category = "Authentication/database service error";
    } else if (response.status >= 500) {
      category = "Backend server error";
    }
    throw new Error(`${category} (HTTP ${response.status}): ${detail}`);
  }

  if (
    typeof result !== "object" ||
    result === null ||
    !("user_id" in result) ||
    typeof result.user_id !== "string" ||
    !("email" in result) ||
    typeof result.email !== "string" ||
    !("role" in result) ||
    result.role !== "committee" ||
    !("venue_id" in result) ||
    typeof result.venue_id !== "string" ||
    !("message" in result) ||
    typeof result.message !== "string"
  ) {
    throw new Error("The registration service returned an invalid response.");
  }

  return {
    user_id: result.user_id,
    email: result.email,
    role: result.role,
    venue_id: result.venue_id,
    message: result.message,
  };
}
