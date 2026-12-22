// Calls over one WebSocket, whose replies may arrive in any order.
// tag::socket[]
export class SocketClient {
  #pending = new Map();
  #last = 0;

  constructor(socket, onNotification = () => {}) {
    this.socket = socket;
    this.onNotification = onNotification;
    socket.addEventListener("message", ({data}) => this.#receive(data));
    socket.addEventListener("close", () => {
      for (const id of this.#pending.keys()) {
        this.#settle(id, ({reject}) => reject(new Error("closed")));
      }
    });
  }

  call(method, params, patience = 3000) {
    const id = `c${this.#last += 1}`;
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => this.#settle(id, () =>
        reject(new Error("no reply in time"))), patience);
      this.#pending.set(id, {resolve, reject, timer});
      this.socket.send(
        JSON.stringify({jsonrpc: "2.0", id, method, params}));
    });
  }
  // end::socket[]

  // tag::settle[]
  #settle(id, finish) {
    const entry = this.#pending.get(id);
    if (entry === undefined) return;  // Too late, or never asked.
    clearTimeout(entry.timer);
    this.#pending.delete(id);
    finish(entry);
  }

  #receive(data) {
    const message = readMessage(data);
    if (message === null) return this.socket.close();
    if (Object.hasOwn(message, "method")) {
      return this.onNotification(message);
    }
    this.#settle(message.id, ({resolve, reject}) => {
      if (Object.hasOwn(message, "error")) {
        const {code, message: text} = message.error;
        reject(Object.assign(new Error(text), {code}));
      } else {
        resolve(message.result);
      }
    });
  }
}
// end::settle[]

// tag::message[]
function readMessage(data) {
  let message;
  try {
    message = JSON.parse(data);
  } catch {
    return null;
  }
  if (message?.jsonrpc !== "2.0") return null;
  if (Object.hasOwn(message, "method")) return message;
  const failed = Object.hasOwn(message, "error");
  if (failed === Object.hasOwn(message, "result")) return null;
  return !failed || Number.isInteger(message.error?.code)
    ? message : null;
}
// end::message[]
