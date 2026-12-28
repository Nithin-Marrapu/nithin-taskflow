/**
 * Live updates: one WebSocket per browser tab, shared by every page.
 *
 *   <LiveUpdatesProvider>   opens /api/ws?token=... while someone is logged in,
 *                           reconnects if the connection drops, and pings every
 *                           25 s so proxies don't close it for being idle.
 *   useLiveEvent(types, fn) lets any component react to events, e.g.
 *                           useLiveEvent(["task_changed"], reloadTasks)
 *   useLiveStatus()         true while connected (shown as the green "Live" dot).
 *
 * Events come from the backend (see app/api/routes/realtime.py):
 *   task_changed, comment, notification.
 */
import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";

import { tokenStore } from "../api/client.js";
import { useAuth } from "../context/AuthContext.jsx";

const LiveContext = createContext({ subscribe: () => () => {}, connected: false });

const PING_EVERY_MS = 25_000;
const MAX_RETRY_DELAY_MS = 30_000;

/** ws://host/api/ws?token=... (wss:// when the site uses https). */
function socketUrl(token) {
  const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${protocol}//${window.location.host}/api/ws?token=${encodeURIComponent(token)}`;
}

// Wrap the app in this so every page can listen for live events.
export function LiveUpdatesProvider({ children }) {
  const { user } = useAuth();
  const listeners = useRef(new Set()); // every (event) => {} function currently listening
  const [connected, setConnected] = useState(false);

  useEffect(() => {
    if (!user) return undefined; // nobody logged in: no connection

    let socket = null;
    let pingTimer = null;
    let retryTimer = null;
    let retryDelay = 1000;
    let stopped = false;

    // Open the connection; on close, try again with a growing delay (1 s, 2 s, 4 s... max 30 s).
    const connect = () => {
      const token = tokenStore.get();
      if (!token || stopped) return;
      socket = new WebSocket(socketUrl(token));

      socket.onopen = () => {
        setConnected(true);
        retryDelay = 1000;
        pingTimer = setInterval(() => socket.readyState === WebSocket.OPEN && socket.send("ping"), PING_EVERY_MS);
      };
      socket.onmessage = (message) => {
        const event = JSON.parse(message.data);
        if (event.type !== "pong") listeners.current.forEach((listener) => listener(event));
      };
      socket.onclose = () => {
        setConnected(false);
        clearInterval(pingTimer);
        if (!stopped) {
          retryTimer = setTimeout(connect, retryDelay);
          retryDelay = Math.min(retryDelay * 2, MAX_RETRY_DELAY_MS);
        }
      };
    };

    connect();
    // Clean up when the user logs out or the app closes.
    return () => {
      stopped = true;
      clearInterval(pingTimer);
      clearTimeout(retryTimer);
      socket?.close();
    };
  }, [user]);

  // Add a listener; returns a function that removes it again.
  // useCallback keeps the same function between renders, so listeners don't re-subscribe needlessly.
  const subscribe = useCallback((listener) => {
    listeners.current.add(listener);
    return () => listeners.current.delete(listener);
  }, []);

  return <LiveContext.Provider value={{ subscribe, connected }}>{children}</LiveContext.Provider>;
}

/**
 * Run `onEvent(event)` whenever a live event of one of `types` arrives.
 * The latest `onEvent` is always used, so it can read fresh state.
 */
export function useLiveEvent(types, onEvent) {
  const { subscribe } = useContext(LiveContext);
  const handler = useRef(onEvent);
  handler.current = onEvent;
  const typeKey = types.join(",");

  useEffect(
    () => subscribe((event) => typeKey.split(",").includes(event.type) && handler.current(event)),
    [subscribe, typeKey],
  );
}

/** True while the live connection is open. */
export function useLiveStatus() {
  return useContext(LiveContext).connected;
}
