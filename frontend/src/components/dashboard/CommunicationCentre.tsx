import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import type { AppRole } from "../../lib/auth";
import {
  communicationApi,
  subscribeToVenueChanges,
  volunteerSyncApi,
  type CommunicationUser,
  type ConversationRecord,
  type MessageRecord,
  type NotificationRecord,
  type SyncConnection,
  type TaskRecord,
} from "../../lib/volunteerSync";
import type { Personnel } from "../../types/dashboard";
import DashboardLayout, { committeeNav, volunteerNav } from "./DashboardLayout";
import { Card, Icon, SectionHeader, StatusPill } from "./DashboardPrimitives";

interface CommunicationCentreProps {
  role: AppRole;
  person: Personnel;
  onSignOut: () => void;
  signingOut: boolean;
}

function formatTime(value: string | null | undefined) {
  if (!value) return "Time unavailable";
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? value : parsed.toLocaleString();
}

export default function CommunicationCentre({
  role,
  person,
  onSignOut,
  signingOut,
}: CommunicationCentreProps) {
  const isCommittee = role === "committee";
  const nav = isCommittee ? committeeNav : volunteerNav;
  const activeHref = `/dashboard/${role}/communications`;
  const [users, setUsers] = useState<CommunicationUser[]>([]);
  const [conversations, setConversations] = useState<ConversationRecord[]>([]);
  const [messages, setMessages] = useState<MessageRecord[]>([]);
  const [notifications, setNotifications] = useState<NotificationRecord[]>([]);
  const [tasks, setTasks] = useState<TaskRecord[]>([]);
  const [selectedConversation, setSelectedConversation] = useState("");
  const [selectedUser, setSelectedUser] = useState("");
  const [selectedZone, setSelectedZone] = useState("");
  const [announcementZone, setAnnouncementZone] = useState("");
  const [messageDraft, setMessageDraft] = useState("");
  const [announcementTitle, setAnnouncementTitle] = useState("");
  const [announcementBody, setAnnouncementBody] = useState("");
  const [taskTitle, setTaskTitle] = useState("");
  const [taskInstructions, setTaskInstructions] = useState("");
  const [taskZone, setTaskZone] = useState("");
  const [taskVolunteer, setTaskVolunteer] = useState("");
  const [connection, setConnection] = useState<SyncConnection>("connecting");
  const [unreadMessageCount, setUnreadMessageCount] = useState(0);
  const [lastSync, setLastSync] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const refresh = useCallback(async () => {
    try {
      const [nextUsers, nextConversations, nextNotifications, nextTasks, sync, nextMessages] =
        await Promise.all([
          communicationApi.users(),
          communicationApi.conversations(),
          communicationApi.notifications(),
          communicationApi.tasks(),
          isCommittee ? volunteerSyncApi.committee() : volunteerSyncApi.volunteer(),
          selectedConversation
            ? communicationApi.messages(selectedConversation)
            : Promise.resolve([] as MessageRecord[]),
        ]);
      setUsers(nextUsers);
      setConversations(nextConversations);
      setMessages(nextMessages);
      setNotifications(nextNotifications.notifications);
      setUnreadMessageCount(nextNotifications.unread_messages);
      setTasks(nextTasks);
      setLastSync(sync.synced_at);
      setConnection((current) =>
        current === "offline" || current === "connecting" ? "polling" : current,
      );
      setError("");
      setLoading(false);
      return sync.venue_id;
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Communication data could not be synchronized.");
      setConnection("offline");
      setLoading(false);
      return null;
    }
  }, [isCommittee, selectedConversation]);

  useEffect(() => {
    let active = true;
    let unsubscribe: (() => void) | undefined;
    let refreshTimer: number | undefined;
    let interval: number | undefined;

    function connect(venueId: string) {
      if (!active || unsubscribe) return;
      try {
        unsubscribe = subscribeToVenueChanges(
          venueId,
          [
            "volunteer_status",
            "activity_logs",
            "incident_reports",
            "crowd_observations",
            "conversations",
            "messages",
            "notifications",
            "task_assignments",
          ],
          () => {
            window.clearTimeout(refreshTimer);
            refreshTimer = window.setTimeout(() => {
              if (active) void refresh();
            }, 150);
          },
          (status) => {
            if (!active) return;
            if (status === "SUBSCRIBED") {
              setConnection("realtime");
            } else if (status === "CHANNEL_ERROR" || status === "TIMED_OUT" || status === "CLOSED") {
              setConnection("polling");
            }
          },
        );
      } catch (caught) {
        setConnection("polling");
        setError(caught instanceof Error ? caught.message : "Realtime subscription is unavailable.");
      }
    }

    async function refreshAndConnect() {
      const venueId = await refresh();
      if (venueId) connect(venueId);
    }

    setConnection("connecting");
    void refreshAndConnect();
    interval = window.setInterval(() => {
      if (document.visibilityState === "visible") void refreshAndConnect();
    }, 12_000);
    function reconnectWhenVisible() {
      if (document.visibilityState === "visible") void refreshAndConnect();
    }
    window.addEventListener("online", reconnectWhenVisible);
    document.addEventListener("visibilitychange", reconnectWhenVisible);
    return () => {
      active = false;
      if (interval !== undefined) window.clearInterval(interval);
      window.clearTimeout(refreshTimer);
      unsubscribe?.();
      window.removeEventListener("online", reconnectWhenVisible);
      document.removeEventListener("visibilitychange", reconnectWhenVisible);
    };
  }, [refresh]);

  useEffect(() => {
    let active = true;
    if (!selectedConversation) {
      setMessages([]);
      return () => {
        active = false;
      };
    }
    void (async () => {
      try {
        await communicationApi.markConversationRead(selectedConversation);
        const [history, refreshedNotifications] = await Promise.all([
          communicationApi.messages(selectedConversation),
          communicationApi.notifications(),
        ]);
        if (active) {
          setMessages(history);
          setNotifications(refreshedNotifications.notifications);
          setUnreadMessageCount(refreshedNotifications.unread_messages);
        }
      } catch (caught) {
        if (active) setError(caught instanceof Error ? caught.message : "Conversation history could not be loaded.");
      }
    })();
    return () => {
      active = false;
    };
  }, [selectedConversation]);

  const zones = useMemo(
    () => [...new Set(users.map((user) => user.zone_id).filter((zone): zone is string => Boolean(zone)))].sort(),
    [users],
  );
  const visibleUsers = users.filter((user) => !isCommittee || !selectedZone || user.zone_id === selectedZone);
  const visibleConversations = conversations.filter((conversation) => {
    const user = users.find((entry) => entry.user_id === (isCommittee ? conversation.volunteer_id : conversation.assigned_committee_id));
    return !selectedZone || user?.zone_id === selectedZone;
  });
  const unreadCount = notifications.filter((notification) => !notification.read_at).length;
  const selectedThread = conversations.find((entry) => entry.id === selectedConversation);
  const selectedOtherUserId = selectedThread
    ? isCommittee ? selectedThread.volunteer_id : selectedThread.assigned_committee_id
    : null;
  const selectedOtherUserName = users.find((user) => user.user_id === selectedOtherUserId)?.full_name;

  async function beginConversation(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedUser) return;
    setSending(true);
    try {
      const conversation = await communicationApi.createConversation(selectedUser);
      setSelectedConversation(conversation.id);
      setNotice("Conversation opened.");
      await refresh();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Conversation could not be opened.");
    } finally {
      setSending(false);
    }
  }

  async function submitMessage(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedConversation || !messageDraft.trim()) return;
    setSending(true);
    try {
      const message = await communicationApi.sendMessage(selectedConversation, messageDraft);
      setMessages((current) => [...current, message]);
      setMessageDraft("");
      setNotice("Message sent.");
      await refresh();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Message could not be sent.");
    } finally {
      setSending(false);
    }
  }

  async function submitAnnouncement(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSending(true);
    try {
      const result = await communicationApi.announce(
        announcementTitle,
        announcementBody,
        announcementZone || undefined,
      );
      setAnnouncementTitle("");
      setAnnouncementBody("");
      setNotice(`Announcement delivered to ${result.delivered_to} volunteer(s).`);
      await refresh();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Announcement could not be sent.");
    } finally {
      setSending(false);
    }
  }

  async function submitTask(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!taskVolunteer) return;
    setSending(true);
    try {
      await communicationApi.assignTask({
        volunteer_id: taskVolunteer,
        title: taskTitle,
        instructions: taskInstructions,
        zone_id: taskZone || undefined,
      });
      setTaskTitle("");
      setTaskInstructions("");
      setNotice("Task assigned.");
      await refresh();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Task could not be assigned.");
    } finally {
      setSending(false);
    }
  }

  async function changeTaskStatus(task: TaskRecord, nextStatus: "Accepted" | "Completed" | "Cancelled") {
    try {
      await communicationApi.updateTaskStatus(task.id, nextStatus);
      setNotice(`Task marked ${nextStatus.toLowerCase()}.`);
      await refresh();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Task status could not be changed.");
    }
  }

  async function readNotification(notification: NotificationRecord) {
    if (notification.read_at) return;
    try {
      await communicationApi.markNotificationRead(notification.id);
      await refresh();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Notification could not be marked read.");
    }
  }

  return (
    <DashboardLayout
      role={role}
      person={person}
      title="Communication Centre"
      activeHref={activeHref}
      nav={nav}
      alerts={[]}
      onSignOut={onSignOut}
      signingOut={signingOut}
      onSearch={() => {}}
      unreadMessages={unreadMessageCount}
    >
      <div className="sync-toolbar" role="status">
        <span className={`sync-connection sync-${connection}`}>
          <i />
          {connection === "realtime" ? "Realtime connected" : connection === "polling" ? "Polling fallback · 12 sec" : connection === "offline" ? "Synchronization unavailable" : "Connecting"}
        </span>
        <span>Last successful sync: {formatTime(lastSync)}</span>
        <button type="button" className="outline-button" onClick={() => void refresh()} disabled={loading}>
          <Icon name="arrow" size={14} /> Refresh
        </button>
      </div>
      {error && <p className="sync-error" role="alert">{error}</p>}
      {notice && <p className="sync-notice" role="status">{notice}</p>}

      <div className="communication-grid">
        <Card className="communication-inbox">
          <SectionHeader
            title={isCommittee ? "Volunteer conversations" : "Committee messages"}
            detail={`${visibleConversations.length} conversation(s) · ${unreadCount} unread notification(s)`}
          />
          {users.length > 0 && (
            <form className="communication-start" onSubmit={beginConversation}>
              <label>
                {isCommittee ? "Start or open a volunteer conversation" : "Message an assigned committee official"}
                <select value={selectedUser} onChange={(event) => setSelectedUser(event.target.value)} required>
                  <option value="">Select a person</option>
                  {visibleUsers.map((user) => (
                    <option key={user.user_id} value={user.user_id}>
                      {user.full_name}{user.zone_id ? ` · ${user.zone_id}` : ""}
                    </option>
                  ))}
                </select>
              </label>
              <button className="solid-button" type="submit" disabled={!selectedUser || sending}>Open conversation</button>
            </form>
          )}
          {isCommittee && zones.length > 0 && (
            <label className="communication-filter">
              Filter by zone
              <select value={selectedZone} onChange={(event) => setSelectedZone(event.target.value)}>
                <option value="">All zones</option>
                {zones.map((zone) => <option key={zone}>{zone}</option>)}
              </select>
            </label>
          )}
          {loading ? <p className="empty-copy">Loading conversations…</p> : visibleConversations.length ? (
            <div className="conversation-list">
              {visibleConversations.map((conversation) => {
                const other = users.find((user) => user.user_id === (isCommittee ? conversation.volunteer_id : conversation.assigned_committee_id));
                const hasUnread = notifications.some((notification) =>
                  notification.event_type === "message"
                  && notification.read_at === null
                  && notification.payload.conversation_id === conversation.id,
                );
                return (
                  <button
                    className={`conversation-row ${selectedConversation === conversation.id ? "selected" : ""}`}
                    type="button"
                    key={conversation.id}
                    onClick={() => setSelectedConversation(conversation.id)}
                  >
                    <span className="conversation-avatar">{(other?.full_name || "CS").slice(0, 1).toUpperCase()}</span>
                    <span><strong>{other?.full_name ?? "Committee conversation"}</strong><small>{other?.zone_id ?? "Assigned venue"} · {formatTime(conversation.updated_at)}</small></span>
                    {hasUnread && <i aria-label="Unread messages" />}
                  </button>
                );
              })}
            </div>
          ) : <div className="empty-state"><Icon name="users" /><strong>No conversations yet</strong><span>Select an assigned person to start one.</span></div>}
        </Card>

        <Card className="communication-thread">
          <SectionHeader
            title={selectedConversation ? "Conversation history" : "Select a conversation"}
            detail={selectedOtherUserName ? `With ${selectedOtherUserName}` : "Messages are stored for this venue."}
          />
          {selectedConversation ? (
            <>
              <div className="message-history" aria-live="polite">
                {messages.map((message) => {
                  const mine = isCommittee
                    ? message.recipient_id === selectedThread?.volunteer_id
                    : message.sender_id === selectedThread?.volunteer_id;
                  return (
                    <article className={`message-bubble ${mine ? "message-mine" : ""}`} key={message.id}>
                      <p>{message.body}</p>
                      <small>{formatTime(message.created_at)} · {message.read_at ? `Read ${formatTime(message.read_at)}` : `Delivered ${formatTime(message.delivered_at)}`}</small>
                    </article>
                  );
                })}
                {!messages.length && <div className="empty-state compact-empty"><strong>No messages yet</strong><span>Send a message to begin this conversation.</span></div>}
              </div>
              <form className="message-composer" onSubmit={submitMessage}>
                <label htmlFor="communication-message">Message</label>
                <textarea id="communication-message" value={messageDraft} onChange={(event) => setMessageDraft(event.target.value)} rows={3} maxLength={4000} required placeholder="Write a message..." />
                <button className="solid-button" type="submit" disabled={sending || !messageDraft.trim()}><Icon name="arrow" size={15} /> Send message</button>
              </form>
            </>
          ) : <div className="empty-state"><Icon name="bell" /><strong>Messages and delivery status</strong><span>Choose a conversation to view its messages and read receipts.</span></div>}
        </Card>
      </div>

      <div className="communication-grid communication-secondary">
        <Card>
          <SectionHeader title="Announcements" detail={isCommittee ? "Send to all volunteers or a selected zone." : "Committee announcements for your account."} />
          {isCommittee ? (
            <form className="communication-form" onSubmit={submitAnnouncement}>
              <label>Title<input value={announcementTitle} onChange={(event) => setAnnouncementTitle(event.target.value)} maxLength={160} required /></label>
              <label>Announcement<textarea value={announcementBody} onChange={(event) => setAnnouncementBody(event.target.value)} rows={3} maxLength={2000} required /></label>
              {zones.length > 0 && <label>Audience zone<select value={announcementZone} onChange={(event) => setAnnouncementZone(event.target.value)}><option value="">All volunteers</option>{zones.map((zone) => <option key={zone}>{zone}</option>)}</select></label>}
              <button className="solid-button" type="submit" disabled={sending}>Send announcement</button>
            </form>
          ) : notifications.filter((item) => item.event_type === "announcement").length ? (
            <div className="notification-list">
              {notifications.filter((item) => item.event_type === "announcement").map((notification) => (
                <article key={notification.id} className={notification.read_at ? "" : "notification-unread"}>
                  <strong>{notification.title}</strong>
                  <p>{String(notification.payload.body ?? "")}</p>
                  <small>{formatTime(notification.created_at)}{notification.payload.zone_id ? ` · ${String(notification.payload.zone_id)}` : " · All volunteers"}</small>
                  {!notification.read_at && <button className="text-button" type="button" onClick={() => void readNotification(notification)}>Mark read</button>}
                </article>
              ))}
            </div>
          ) : <div className="empty-state compact-empty"><strong>No announcements</strong><span>New committee announcements appear here.</span></div>}
        </Card>

        <Card>
          <SectionHeader title="Task assignments" detail={isCommittee ? "Assign a task to a venue volunteer." : "Tasks assigned to your volunteer account."} />
          {isCommittee ? (
            <form className="communication-form" onSubmit={submitTask}>
              <label>Volunteer<select value={taskVolunteer} onChange={(event) => setTaskVolunteer(event.target.value)} required><option value="">Select a volunteer</option>{users.map((user) => <option key={user.user_id} value={user.user_id}>{user.full_name}{user.zone_id ? ` · ${user.zone_id}` : ""}</option>)}</select></label>
              <label>Task title<input value={taskTitle} onChange={(event) => setTaskTitle(event.target.value)} maxLength={160} required /></label>
              <label>Instructions<textarea value={taskInstructions} onChange={(event) => setTaskInstructions(event.target.value)} rows={3} maxLength={2000} required /></label>
              <label>Zone (optional)<input value={taskZone} onChange={(event) => setTaskZone(event.target.value)} maxLength={160} /></label>
              <button className="solid-button" type="submit" disabled={sending || !taskVolunteer}>Assign task</button>
            </form>
          ) : null}
          {tasks.length ? <div className="task-list">{tasks.map((task) => (
            <article key={task.id}>
              <div><strong>{task.title}</strong><p>{task.instructions}</p><small>{task.zone_id ?? "No zone specified"} · {formatTime(task.created_at)}</small></div>
              <StatusPill>{task.status}</StatusPill>
              {!isCommittee && task.status === "Assigned" && <button type="button" className="text-button" onClick={() => void changeTaskStatus(task, "Accepted")}>Accept</button>}
              {!isCommittee && task.status === "Accepted" && <button type="button" className="text-button" onClick={() => void changeTaskStatus(task, "Completed")}>Complete</button>}
            </article>
          ))}</div> : <div className="empty-state compact-empty"><strong>No task assignments</strong><span>Tasks assigned for this venue appear here.</span></div>}
        </Card>
      </div>

      <Card className="communication-notifications">
        <SectionHeader title="Notifications" detail="Message, task, assistance, and venue activity notices." />
        {notifications.length ? <div className="notification-list">{notifications.map((notification) => (
          <article key={notification.id} className={notification.read_at ? "" : "notification-unread"}>
            <strong>{notification.title}</strong><small>{notification.event_type} · {formatTime(notification.created_at)}</small>
            {!notification.read_at && <button type="button" className="text-button" onClick={() => void readNotification(notification)}>Mark read</button>}
          </article>
        ))}</div> : <div className="empty-state compact-empty"><strong>No notifications</strong><span>New activity notifications will appear here.</span></div>}
      </Card>
    </DashboardLayout>
  );
}
