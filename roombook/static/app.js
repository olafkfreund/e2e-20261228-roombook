/* Roombook web page.
 *
 * All DOM is built with createElement + textContent so user-supplied text is
 * always rendered as text and never parsed as HTML.
 */
(function () {
  "use strict";

  var rooms = [];

  function $(id) {
    return document.getElementById(id);
  }

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) {
      node.className = className;
    }
    if (text !== undefined && text !== null) {
      node.textContent = String(text);
    }
    return node;
  }

  function clear(node) {
    while (node.firstChild) {
      node.removeChild(node.firstChild);
    }
  }

  // ------------------------------------------------------------- messages

  function showStatus(message) {
    $("error").textContent = "";
    $("status").textContent = message;
  }

  function showError(message) {
    $("status").textContent = "";
    $("error").textContent = message;
  }

  function fieldName(loc) {
    if (!Array.isArray(loc)) {
      return "";
    }
    var parts = loc.filter(function (part) {
      return part !== "body" && part !== "query" && part !== "path";
    });
    return parts.join(".");
  }

  function describeDetail(detail, statusCode) {
    if (typeof detail === "string" && detail) {
      return detail;
    }
    if (Array.isArray(detail) && detail.length) {
      return detail
        .map(function (item) {
          if (item && typeof item === "object") {
            var name = fieldName(item.loc);
            var msg = item.msg ? String(item.msg) : "Invalid value";
            return name ? name + ": " + msg : msg;
          }
          return String(item);
        })
        .join("\n");
    }
    return "Request failed (HTTP " + statusCode + ")";
  }

  function ApiError(message, status) {
    this.message = message;
    this.status = status;
  }

  async function api(method, path, body) {
    var options = { method: method, headers: { Accept: "application/json" } };
    if (body !== undefined) {
      options.headers["Content-Type"] = "application/json";
      options.body = JSON.stringify(body);
    }
    var response;
    try {
      response = await fetch(path, options);
    } catch (err) {
      throw new ApiError("Could not reach the server. Please try again.", 0);
    }
    if (response.status === 204) {
      return null;
    }
    var data = null;
    try {
      data = await response.json();
    } catch (err) {
      data = null;
    }
    if (!response.ok) {
      var detail = data && typeof data === "object" ? data.detail : null;
      throw new ApiError(describeDetail(detail, response.status), response.status);
    }
    return data;
  }

  function handleError(err) {
    if (err instanceof ApiError) {
      showError(err.message);
    } else {
      showError("Something went wrong: " + (err && err.message ? err.message : String(err)));
    }
  }

  // ---------------------------------------------------------------- times

  function localToIso(value) {
    if (!value) {
      return null;
    }
    var date = new Date(value);
    if (isNaN(date.getTime())) {
      return null;
    }
    return date.toISOString();
  }

  var localFormat = new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  });

  function formatLocal(iso) {
    var date = new Date(iso);
    if (isNaN(date.getTime())) {
      return String(iso);
    }
    return localFormat.format(date);
  }

  function formatUtc(iso) {
    var date = new Date(iso);
    if (isNaN(date.getTime())) {
      return String(iso);
    }
    return date.toISOString().slice(0, 16).replace("T", " ") + " UTC";
  }

  function roomName(roomId) {
    for (var i = 0; i < rooms.length; i++) {
      if (rooms[i].id === roomId) {
        return rooms[i].name;
      }
    }
    return "Room #" + roomId;
  }

  // ---------------------------------------------------------------- rooms

  function roomLabel(room) {
    return room.name + " (capacity " + room.capacity + ")";
  }

  function fillRoomSelect(select, placeholder) {
    var previous = select.value;
    clear(select);
    var first = el("option", null, placeholder);
    first.value = "";
    select.appendChild(first);
    rooms.forEach(function (room) {
      var option = el("option", null, roomLabel(room));
      option.value = String(room.id);
      select.appendChild(option);
    });
    if (previous && rooms.some(function (r) { return String(r.id) === previous; })) {
      select.value = previous;
    }
  }

  function renderRooms() {
    var list = $("rooms-list");
    clear(list);
    rooms.forEach(function (room) {
      var item = el("li");
      item.appendChild(el("span", "booking-title", room.name));
      item.appendChild(el("span", "meta", " — capacity " + room.capacity));
      list.appendChild(item);
    });
    $("rooms-empty").hidden = rooms.length > 0;
    fillRoomSelect($("booking-room"), rooms.length ? "Choose a room" : "Add a room first");
    fillRoomSelect($("filter-room"), "All rooms");
  }

  async function loadRooms() {
    rooms = (await api("GET", "/api/rooms")) || [];
    renderRooms();
  }

  async function onAddRoom(event) {
    event.preventDefault();
    var form = event.currentTarget;
    var name = $("room-name").value.trim();
    var capacityText = $("room-capacity").value.trim();
    if (!name) {
      showError("Please enter a room name.");
      return;
    }
    var capacity = Number(capacityText);
    if (!capacityText || !Number.isInteger(capacity) || capacity < 1) {
      showError("Capacity must be a whole number of at least 1.");
      return;
    }
    try {
      var room = await api("POST", "/api/rooms", { name: name, capacity: capacity });
      form.reset();
      await loadRooms();
      showStatus("Room “" + room.name + "” added.");
    } catch (err) {
      handleError(err);
    }
  }

  // ------------------------------------------------------------- bookings

  function renderBookings(bookings) {
    var list = $("bookings-list");
    clear(list);
    bookings.forEach(function (booking) {
      var item = el("li");
      var info = el("div", "booking-info");
      info.appendChild(el("div", "booking-title", booking.title));
      info.appendChild(
        el(
          "div",
          "meta",
          roomName(booking.room_id) +
            " · organised by " +
            booking.organiser +
            " · " +
            booking.attendees +
            (booking.attendees === 1 ? " attendee" : " attendees")
        )
      );
      info.appendChild(
        el("div", null, formatLocal(booking.start) + " – " + formatLocal(booking.end))
      );
      info.appendChild(
        el("div", "meta", formatUtc(booking.start) + " – " + formatUtc(booking.end))
      );
      item.appendChild(info);

      var cancel = el("button", "danger", "Cancel");
      cancel.type = "button";
      cancel.setAttribute("aria-label", "Cancel booking " + booking.title);
      cancel.addEventListener("click", function () {
        cancelBooking(booking);
      });
      item.appendChild(cancel);
      list.appendChild(item);
    });
    $("bookings-empty").hidden = bookings.length > 0;
  }

  async function loadBookings() {
    var params = new URLSearchParams();
    var roomId = $("filter-room").value;
    var date = $("filter-date").value;
    if (roomId) {
      params.set("room_id", roomId);
    }
    if (date) {
      params.set("date", date);
    }
    var query = params.toString();
    var bookings = (await api("GET", "/api/bookings" + (query ? "?" + query : ""))) || [];
    renderBookings(bookings);
    return bookings;
  }

  async function onFilterBookings(event) {
    event.preventDefault();
    try {
      var bookings = await loadBookings();
      showStatus(bookings.length + (bookings.length === 1 ? " booking" : " bookings") + " shown.");
    } catch (err) {
      handleError(err);
    }
  }

  async function onClearFilters() {
    $("filter-room").value = "";
    $("filter-date").value = "";
    try {
      await loadBookings();
      showStatus("Showing all bookings.");
    } catch (err) {
      handleError(err);
    }
  }

  async function cancelBooking(booking) {
    var question =
      "Cancel “" + booking.title + "” on " + formatLocal(booking.start) + "?";
    if (!window.confirm(question)) {
      return;
    }
    try {
      await api("DELETE", "/api/bookings/" + encodeURIComponent(booking.id));
      await loadBookings();
      showStatus("Booking “" + booking.title + "” cancelled.");
    } catch (err) {
      handleError(err);
    }
  }

  async function onBookRoom(event) {
    event.preventDefault();
    var form = event.currentTarget;
    var roomId = $("booking-room").value;
    var title = $("booking-title").value.trim();
    var organiser = $("booking-organiser").value.trim();
    var attendeesText = $("booking-attendees").value.trim();
    var start = localToIso($("booking-start").value);
    var end = localToIso($("booking-end").value);

    var problems = [];
    if (!roomId) {
      problems.push("Choose a room.");
    }
    if (!title) {
      problems.push("Enter a title.");
    }
    if (!organiser) {
      problems.push("Enter an organiser.");
    }
    var attendees = Number(attendeesText);
    if (!attendeesText || !Number.isInteger(attendees) || attendees < 1) {
      problems.push("Attendees must be a whole number of at least 1.");
    }
    if (!start) {
      problems.push("Enter a valid start time.");
    }
    if (!end) {
      problems.push("Enter a valid end time.");
    }
    if (problems.length) {
      showError(problems.join("\n"));
      return;
    }

    try {
      var booking = await api("POST", "/api/bookings", {
        room_id: Number(roomId),
        title: title,
        organiser: organiser,
        attendees: attendees,
        start: start,
        end: end,
      });
      form.reset();
      fillRoomSelect($("booking-room"), rooms.length ? "Choose a room" : "Add a room first");
      await loadBookings();
      showStatus(
        "Booked “" +
          booking.title +
          "” in " +
          roomName(booking.room_id) +
          ", " +
          formatLocal(booking.start) +
          " – " +
          formatLocal(booking.end) +
          "."
      );
    } catch (err) {
      handleError(err);
    }
  }

  // --------------------------------------------------------- availability

  async function onFindFree(event) {
    event.preventDefault();
    var start = localToIso($("free-start").value);
    var end = localToIso($("free-end").value);
    var capacityText = $("free-capacity").value.trim() || "1";
    var capacity = Number(capacityText);
    var problems = [];
    if (!start) {
      problems.push("Enter a valid start time.");
    }
    if (!end) {
      problems.push("Enter a valid end time.");
    }
    if (!Number.isInteger(capacity) || capacity < 1) {
      problems.push("Minimum capacity must be a whole number of at least 1.");
    }
    if (problems.length) {
      showError(problems.join("\n"));
      return;
    }

    var params = new URLSearchParams({ start: start, end: end, capacity: String(capacity) });
    var list = $("free-list");
    var summary = $("free-summary");
    try {
      var free = (await api("GET", "/api/availability?" + params.toString())) || [];
      clear(list);
      free.forEach(function (room) {
        list.appendChild(el("li", null, roomLabel(room)));
      });
      summary.textContent = free.length
        ? free.length + (free.length === 1 ? " room is" : " rooms are") + " free."
        : "No rooms are free for that time and capacity.";
      summary.hidden = false;
      showStatus(
        "Searched " + formatLocal(start) + " – " + formatLocal(end) + " (" +
          formatUtc(start) + " – " + formatUtc(end) + ")."
      );
    } catch (err) {
      clear(list);
      summary.hidden = true;
      handleError(err);
    }
  }

  // ----------------------------------------------------------------- init

  async function init() {
    var tz = "";
    try {
      tz = Intl.DateTimeFormat().resolvedOptions().timeZone || "";
    } catch (err) {
      tz = "";
    }
    $("local-tz").textContent = tz || "browser time";

    $("room-form").addEventListener("submit", onAddRoom);
    $("booking-form").addEventListener("submit", onBookRoom);
    $("availability-form").addEventListener("submit", onFindFree);
    $("bookings-filter").addEventListener("submit", onFilterBookings);
    $("filter-clear").addEventListener("click", onClearFilters);

    try {
      await loadRooms();
      await loadBookings();
    } catch (err) {
      handleError(err);
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
