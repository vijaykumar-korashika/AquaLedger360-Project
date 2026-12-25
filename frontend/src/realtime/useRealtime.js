
import { useEffect } from "react";
import { useQueryClient } from "@tanstack/react-query";

import { api } from "../api/client";
import { useToast } from "../components/Toasts";

const WS_URL =
  import.meta.env.VITE_WS_URL ?? "ws://127.0.0.1:8000/ws/events/";

// Query keys that should be refreshed when an event is received.
export const INVALIDATIONS = {
  "stock.changed": [
    ["stock"],
    ["reports"],
    ["goods-receipts"],
  ],

  "order.status": [
    ["sales-orders"],
    ["stock"],
    ["dues"],
    ["reports"],
  ],

  "purchase.status": [
    ["purchase-orders"],
    ["goods-receipts"],
  ],

  "dispatch.status": [
    ["dispatches"],
    ["sales-orders"],
    ["stock"],
    ["reports"],
  ],

  "payment.changed": [
    ["payments"],
    ["dues"],
    ["reports"],
    ["sales-orders"],
    ["purchase-orders"],
  ],

  "notification.new": [
    ["notifications"],
  ],
};

export function useRealtime() {
  const queryClient = useQueryClient();
  const toast = useToast();

  useEffect(() => {
    let socket = null;
    let reconnectTimer = null;

    let attempt = 0;
    let stopped = false;
    let connecting = false;

    // Handle events received from the WebSocket server.
    const handleEvent = (payload) => {
      const { event, data = {} } = payload ?? {};

      if (!event) return;

      const queryKeys = INVALIDATIONS[event] ?? [];

      queryKeys.forEach((queryKey) => {
        queryClient.invalidateQueries({
          queryKey,
        });
      });

      // Show notification toast.
      if (event === "notification.new") {
        toast(data.title || "You have a new notification.");
      }
    };

    // Reconnect using exponential backoff.
    const scheduleReconnect = () => {
      if (stopped || reconnectTimer) return;

      const delay = Math.min(
        30000,
        1000 * 2 ** attempt,
      );

      attempt += 1;

      reconnectTimer = setTimeout(() => {
        reconnectTimer = null;
        connect();
      }, delay);
    };

    // Establish WebSocket connection.
    async function connect() {
      if (stopped || connecting || socket) return;

      connecting = true;

      try {
        // Generate a one-time WebSocket ticket.
        const { data } = await api.post("/realtime/ticket/");

        if (stopped) return;

        if (!data?.ticket) {
          throw new Error("WebSocket ticket was not received.");
        }

        const ws = new WebSocket(
          `${WS_URL}?ticket=${encodeURIComponent(data.ticket)}`,
        );

        socket = ws;

        ws.onopen = () => {
          if (stopped) {
            ws.close();
            return;
          }

          attempt = 0;
        };

        ws.onmessage = (message) => {
          if (stopped) return;

          try {
            const payload = JSON.parse(message.data);
            handleEvent(payload);
          } catch (error) {
            console.error(
              "Invalid WebSocket message:",
              error,
            );
          }
        };

        ws.onerror = (error) => {
          console.error("WebSocket error:", error);
        };

        ws.onclose = () => {
          if (socket === ws) {
            socket = null;
          }

          if (!stopped) {
            scheduleReconnect();
          }
        };
      } catch (error) {
        console.error(
          "WebSocket connection failed:",
          error,
        );

        scheduleReconnect();
      } finally {
        connecting = false;
      }
    }

    // Initial connection.
    connect();

    // Cleanup when component unmounts.
    return () => {
      stopped = true;

      if (reconnectTimer) {
        clearTimeout(reconnectTimer);
        reconnectTimer = null;
      }

      if (socket) {
        socket.onopen = null;
        socket.onmessage = null;
        socket.onerror = null;
        socket.onclose = null;

        socket.close();
        socket = null;
      }
    };
  }, [queryClient, toast]);
}
