import { useEffect, useRef, useState } from "react";
import { videoAnalysisApi } from "../lib/videoAnalysis";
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
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, loading]);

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
      setError(
        err instanceof Error
          ? err.message
          : "AI responses are temporarily unavailable. Please try again shortly.",
      );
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
