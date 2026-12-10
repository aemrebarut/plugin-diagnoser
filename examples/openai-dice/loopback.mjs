// The upstream Express entrypoint omits a host argument. Bind its single HTTP
// listener to IPv4 loopback while preserving the upstream server file verbatim.
import { Server } from "node:http";
const listen = Server.prototype.listen;
Server.prototype.listen = function (port, callback) {
  if (port !== Number(process.env.PORT) || typeof callback !== "function") {
    throw new Error("Unexpected HTTP listener in the pinned example");
  }
  return listen.call(this, port, "127.0.0.1", callback);
};
