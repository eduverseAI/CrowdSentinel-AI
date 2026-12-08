import { useEffect, useRef, useState } from "react";
import { videoAnalysisApi } from "../lib/videoAnalysis";
import type { HelpErrorCategory, HelpFAQEntry } from "../types/videoAnalysis";
import "./HelpCentre.css";

type MessageRole = "user" | "assistant";

interface ChatMessage {
  id: string;
  role: MessageRole;
  content: string;
  timestamp: string;
  isWelcome?: boolean;
  failed?: boolean;
}

const WELCOME_MESSAGE =
  "Welcome to the CrowdSentinel Help Centre. Ask me anything about CrowdSentinel's features and limitations, or general crowd-awareness and preparedness guidance. For immediate emergencies, always follow instructions from verified authorities and local emergency services.";

export function buildConversationHistoryForApi(
  messages: Pick<ChatMessage, "role" | "content" | "isWelcome" | "failed">[],
  maxMessages: number = 6,
): Array<{ role: MessageRole; content: string }> {
  const completed: Array<{ role: MessageRole; content: string }> = [];
  for (const msg of messages) {
    if (msg.isWelcome || msg.failed) continue;
    const content = msg.content.trim();
    if (!content) continue;
    if (msg.role === "user") {
      if (completed.length > 0 && completed[completed.length - 1].role === "user") {
        // Drop previous unanswered user turn before starting the next one
        completed.pop();
      }
      completed.push({ role: "user", content });
    } else if (msg.role === "assistant" && completed.length > 0 && completed[completed.length - 1].role === "user") {
      completed.push({ role: "assistant", content });
    }
  }
  // Ensure history only contains completed user -> assistant pairs
  if (completed.length > 0 && completed[completed.length - 1].role === "user") {
    completed.pop();
  }
  const sliced = completed.slice(-maxMessages);
  if (sliced.length > 0 && sliced[0].role === "assistant") {
    sliced.shift();
  }
  return sliced;
}

const ERROR_CATEGORY_MESSAGES: Record<HelpErrorCategory, string> = {
  location_unsupported:
    "AI assistant is temporarily unavailable from the server region. You can review the FAQ guidance below.",
  auth_error:
    "AI Help Centre configuration requires attention. You can review the FAQ guidance below.",
  model_unavailable:
    "Configured AI model is temporarily unavailable. You can review the FAQ guidance below.",
  rate_limited:
    "AI responses are temporarily rate-limited. Please wait a moment and try again.",
  client_rate_limited:
    "Too many requests. Please wait a moment before sending another question.",
  timeout:
    "AI response timed out. Please try again or review the FAQ guidance below.",
  provider_unavailable:
    "AI responses are temporarily unavailable. Please try again in a moment or review the FAQ guidance below.",
  invalid_request:
    "Your message could not be processed. Please rephrase and try again.",
  unconfigured:
    "AI Help Centre is not configured on the server. Please review the FAQ guidance below.",
  network_error:
    "Could not reach the Help Centre service. Check your connection or review the FAQ guidance below.",
  unknown:
    "AI responses are temporarily unavailable. Please try again shortly.",
};

export function formatHelpChatError(err: unknown): string {
  if (typeof err === "object" && err !== null && "category" in err) {
    const category = (err as { category?: string }).category as HelpErrorCategory | undefined;
    if (category && category in ERROR_CATEGORY_MESSAGES) {
      return ERROR_CATEGORY_MESSAGES[category];
    }
  }
  if (err instanceof Error && err.message.trim()) {
    return err.message;
  }
  return ERROR_CATEGORY_MESSAGES.unknown;
}

export function matchHelpFaqs(
  query: string,
  faqs: HelpFAQEntry[],
  limit: number = 2,
): HelpFAQEntry[] {
  if (!faqs.length) return [];
  const tokens = query
    .toLowerCase()
    .split(/[^a-z0-9]+/)
    .filter((token) => token.length >= 3);
  if (!tokens.length) {
    return faqs.slice(0, limit);
  }
  const scored = faqs
    .map((faq, index) => {
      const haystack = `${faq.question} ${faq.answer}`.toLowerCase();
      const score = tokens.reduce((acc, token) => (haystack.includes(token) ? acc + 1 : acc), 0);
      return { faq, score, index };
    })
    .filter((item) => item.score > 0)
    .sort((a, b) => b.score - a.score || a.index - b.index);
  if (!scored.length) {
    return faqs.slice(0, limit);
  }
  return scored.slice(0, limit).map((item) => item.faq);
}

function createWelcomeMessage(): ChatMessage {
  return {
    id: "welcome",
    role: "assistant",
    content: WELCOME_MESSAGE,
    timestamp: new Date().toISOString(),
    isWelcome: true,
  };
}

export default function HelpCentre() {
  const [messages, setMessages] = useState<ChatMessage[]>(() => [
    createWelcomeMessage(),
  ]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [cachedFaqs, setCachedFaqs] = useState<HelpFAQEntry[] | null>(null);
  const [fallbackFaqs, setFallbackFaqs] = useState<HelpFAQEntry[]>([]);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, loading]);

  const loadFallbackFaqs = async (query: string) => {
    try {
      let faqs = cachedFaqs;
      if (!faqs) {
        const faqResp = await videoAnalysisApi.publicHelp.getFaqs();
        faqs = faqResp.faqs ?? [];
        setCachedFaqs(faqs);
      }
      setFallbackFaqs(matchHelpFaqs(query, faqs));
    } catch {
      // Keep error banner clean if FAQ fetch is unreachable.
    }
  };

  const sendMessage = async () => {
    const text = input.trim();
    if (!text || loading) return;

    const messageId = `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
    const userMessage: ChatMessage = {
      id: messageId,
      role: "user",
      content: text,
      timestamp: new Date().toISOString(),
    };
    const conversationHistory = buildConversationHistoryForApi(messages);
    const nextHistory = [...messages, userMessage];
    setMessages(nextHistory);
    setInput("");
    setLoading(true);
    setError(null);
    setFallbackFaqs([]);

    try {
      const result = await videoAnalysisApi.publicHelp.chat({
        message: text,
        conversation_history: conversationHistory,
      });

      setMessages((prev) => [
        ...prev,
        {
          id: `${messageId}-reply`,
          role: "assistant",
          content: result.response,
          timestamp: new Date().toISOString(),
        },
      ]);
    } catch (err: unknown) {
      setMessages((prev) =>
        prev.map((m) => (m.id === messageId ? { ...m, failed: true } : m)),
      );
      setError(formatHelpChatError(err));
      void loadFallbackFaqs(text);
    } finally {
      setLoading(false);
      inputRef.current?.focus();
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      void sendMessage();
    }
  };

  const clearChat = () => {
    setMessages([createWelcomeMessage()]);
    setError(null);
    setFallbackFaqs([]);
    inputRef.current?.focus();
  };

  const formatTime = (iso: string) =>
    new Date(iso).toLocaleTimeString([], {
      hour: "2-digit",
      minute: "2-digit",
    });

  return (
    <section
      className="help-centre-section"
      id="help-centre"
      aria-labelledby="help-centre-title"
    >
      <div className="container help-centre-container">
        <header className="help-centre-header">
          <div>
            <span className="section-kicker">AI ASSISTANT</span>
            <h2 id="help-centre-title">Help Centre</h2>
            <p className="help-centre-subtitle">
              Ask questions about CrowdSentinel, crowd awareness, or event preparedness.
              General guidance is not live venue monitoring or emergency dispatch.
            </p>
          </div>
          <button
            type="button"
            className="clear-button cs-btn-glass"
            onClick={clearChat}
            disabled={loading || messages.length <= 1}
            aria-label="Clear conversation"
          >
            New conversation
          </button>
        </header>

        <div className="help-centre-chat">
          <div className="chat-messages" role="log" aria-live="polite">
            {messages.map((msg, index) => (
              <div key={index} className={`chat-message ${msg.role}`}>
                <div className="message-meta">
                  <span>{msg.role === "user" ? "You" : "CrowdSentinel Assistant"}</span>
                  <span>{formatTime(msg.timestamp)}</span>
                </div>
                <div className="message-text">{msg.content}</div>
              </div>
            ))}
            {loading && (
              <div className="chat-message assistant loading" aria-label="Generating response">
                <div className="message-meta">
                  <span>CrowdSentinel Assistant</span>
                  <span>Thinking…</span>
                </div>
                <span className="typing-indicator">
                  <span></span><span></span><span></span>
                </span>
              </div>
            )}
            <div ref={messagesEndRef} />
          </div>

          {error && (
            <div className="chat-error" role="alert">
              <span>{error}</span>
            </div>
          )}

          {fallbackFaqs.length > 0 && (
            <div className="help-centre-faq-fallback" aria-label="FAQ guidance">
              <span className="suggestions-label">Verified Help Centre FAQ</span>
              <div className="faq-fallback-list">
                {fallbackFaqs.map((faq) => (
                  <div key={faq.question} className="faq-fallback-item">
                    <strong>{faq.question}</strong>
                    <p>{faq.answer}</p>
                  </div>
                ))}
              </div>
            </div>
          )}

          <div className="chat-input-area">
            <textarea
              ref={inputRef}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder="Ask a question about CrowdSentinel or crowd safety… (Shift+Enter for new line)"
              rows={2}
              maxLength={2000}
              disabled={loading}
              aria-label="Your question"
            />
            <button
              type="button"
              className="chat-send-btn cs-btn-primary"
              onClick={() => void sendMessage()}
              disabled={loading || !input.trim()}
              aria-label={loading ? "Sending message" : "Send message"}
            >
              {loading ? "Sending…" : "Send"}
            </button>
          </div>
        </div>
      </div>
    </section>
  );
}
