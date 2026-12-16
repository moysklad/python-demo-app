(function () {
  const root = document.body;
  const logEl = document.getElementById("log");
  const getObjectUrl = root ? root.dataset.getObjectUrl || "" : "";
  const objectEl = document.getElementById("object");
  const DEFAULT_REQUEST_TIMEOUT_MS = 5000;
  const USER_CONTEXT_UNAVAILABLE = "Контекст пользователя недоступен";
  const OBJECT_LOAD_ERROR = "Не удалось загрузить объект";

  const describeError = (error) => {
    if (error instanceof Error) {
      return { message: error.message || String(error), name: error.name };
    }
    if (error && typeof error === "object" && "message" in error) {
      return { message: String(error.message), ...(error.name ? { name: String(error.name) } : {}) };
    }
    return { message: String(error) };
  };

  const widgetLog = (label, payload) => {
    const ts = new Date().toISOString().replace("T", " ").replace("Z", "");
    const data = payload ? JSON.stringify(payload, null, 2) : "";
    const message = `[${ts}] ${label}\n${data}\n\n`;

    if (logEl) {
      logEl.textContent = message + logEl.textContent;
    } else {
      console.log(message);
    }
  };

  window.widgetLog = widgetLog;

  const sdkNamespace = window.WidgetSDK;
  const sdk = sdkNamespace ? sdkNamespace.create({ debug: true }) : null;

  if (sdk) {
    window.widgetSdk = sdk;
  }

  const parseMaybeJson = (value) => {
    if (value === undefined || value === null) {
      return undefined;
    }

    const trimmed = String(value).trim();

    if (!trimmed) {
      return undefined;
    }

    try {
      return JSON.parse(trimmed);
    } catch (_) {
      return trimmed;
    }
  };

  const sdkControlIds = [
    "btnSelectFolder",
    "btnNavigate",
    "btnDialog",
    "btnSetDirty",
    "btnClearDirty",
    "btnValidation",
    "btnUpdate",
    "btnShowPopup",
    "btnClosePopup"
  ];

  const setSdkControlsEnabled = (enabled) => {
    sdkControlIds.forEach((id) => {
      const el = document.getElementById(id);

      if (!el) {
        return;
      }

      el.disabled = !enabled;

      if (enabled) {
        el.removeAttribute("title");
        el.removeAttribute("aria-disabled");
      } else {
        el.setAttribute("title", "SDK недоступен");
        el.setAttribute("aria-disabled", "true");
      }
    });
  };

  let objectState = {};

  const valuesEqual = (left, right) => {
    if (left === right) {
      return true;
    }

    if (left && right && typeof left === "object" && typeof right === "object") {
      try {
        return JSON.stringify(left) === JSON.stringify(right);
      } catch (_) {
        return false;
      }
    }

    return false;
  };

  const diffs = (oldState, newState) => {
    const result = new Map();

    if (!newState || typeof newState !== "object") {
      return result;
    }

    for (const key in newState) {
      if (Object.prototype.hasOwnProperty.call(newState, key)) {
        const oldValue = oldState && Object.prototype.hasOwnProperty.call(oldState, key) ? oldState[key] : undefined;

        if (!oldState || !Object.prototype.hasOwnProperty.call(oldState, key) || !valuesEqual(newState[key], oldValue)) {
          result.set(key, newState[key]);
        }
      }
    }

    if (oldState && typeof oldState === "object") {
      for (const key in oldState) {
        if (Object.prototype.hasOwnProperty.call(oldState, key) && (!newState || !Object.prototype.hasOwnProperty.call(newState, key))) {
          result.set(key, "<deleted>");
        }
      }
    }

    return result;
  };

  const formatDiffs = (map) => {
    if (!map || map.size === 0) {
      return "objectState: no changes";
    }

    const lines = [];

    map.forEach((value, key) => {
      if (value && typeof value === "object") {
        lines.push(`${key} = {...}`);
      } else {
        lines.push(`${key} = ${value}`);
      }
    });

    return `objectState changes:\n${lines.join("\n")}`;
  };

  if (!sdk) {
    widgetLog("SDK init skipped", { reason: "WidgetSDK is not available" });
    setSdkControlsEnabled(false);
    return;
  }

  widgetLog("SDK initialized", { debug: true });
  setSdkControlsEnabled(true);

  sdk.autoResizeIframe();

  const userEl = document.getElementById("user");
  const setUserLabel = (label) => {
    if (userEl) {
      userEl.textContent = label;
    }
  };
  const setObjectText = (text) => {
    if (objectEl) {
      objectEl.textContent = text;
    }
  };

  let contextNonce = null;
  let contextRequest = null;
  let activeOpenSeq = 0;

  function postJson(url, body) {
    return fetch(url, {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json" },
      body,
      signal: AbortSignal.timeout(DEFAULT_REQUEST_TIMEOUT_MS)
    });
  }

  function failUserContext(label, payload) {
    widgetLog(label, payload);
    setUserLabel(USER_CONTEXT_UNAVAILABLE);
    return null;
  }

  async function requestUserContext() {
    let token = null;

    try {
      token = await sdk.requestUserContextToken({ timeoutMs: DEFAULT_REQUEST_TIMEOUT_MS });
    } catch (error) {
      return failUserContext("requestUserContextToken error", describeError(error));
    }

    const body = JSON.stringify({ token });
    token = null;

    try {
      const response = await postJson("/entry/user-context", body);
      const payload = await response.json().catch(() => null);

      if (!response.ok || !payload || !payload.user || !payload.contextNonce) {
        return failUserContext("user context exchange failed", {
          status: response.status,
          code: payload && payload.code
        });
      }

      contextNonce = payload.contextNonce;
      setUserLabel(`${payload.user.userUid} (${payload.user.role})`);
      widgetLog("user context ready", payload.user);
      return contextNonce;
    } catch (error) {
      return failUserContext("user context exchange error", describeError(error));
    }
  }

  function ensureUserContext(staleNonce) {
    if (staleNonce !== undefined && contextNonce === staleNonce) {
      contextNonce = null;
    }

    if (contextNonce !== null) {
      return Promise.resolve(contextNonce);
    }

    if (!contextRequest) {
      contextRequest = requestUserContext().finally(() => {
        contextRequest = null;
      });
    }

    return contextRequest;
  }

  async function loadObject(objectId, initialNonce) {
    let usedNonce = initialNonce;
    let response = await postJson(getObjectUrl, JSON.stringify({ contextNonce: usedNonce, objectId }));

    if (response.status === 401) {
      if (response.body && typeof response.body.cancel === "function") {
        void response.body.cancel().catch(() => undefined);
      }
      widgetLog("object fetch unauthorized, refreshing user context", { status: 401 });

      const refreshedNonce = await ensureUserContext(usedNonce);
      if (refreshedNonce === null) {
        return null;
      }

      usedNonce = refreshedNonce;
      response = await postJson(getObjectUrl, JSON.stringify({ contextNonce: usedNonce, objectId }));
    }

    const text = await response.text();

    if (!response.ok) {
      if (response.status === 401 && contextNonce === usedNonce) {
        contextNonce = null;
      }
      throw new Error(`HTTP ${response.status}: ${text}`);
    }

    return text;
  }

  /**
   * Подготовка виджета при событии Open:
   * - контекст пользователя запрашивается один раз на iframe и переиспользуется между Open;
   * - при 401 от getObjectUrl контекст обновляется и загрузка объекта повторяется один раз;
   * - на каждый актуальный Open в конце подготовки (успех, ошибка или таймаут) отправляется OpenFeedback.
   */
  async function handleOpen(message) {
    widgetLog("Event: Open", message);

    const openSeq = ++activeOpenSeq;
    const isCurrentOpen = () => activeOpenSeq === openSeq;
    const objectId = message && message.objectId != null ? String(message.objectId).trim() : "";
    const fallbackObject = objectId === "" ? "—" : OBJECT_LOAD_ERROR;

    try {
      const nonce = await ensureUserContext();
      if (!isCurrentOpen()) {
        return;
      }

      if (nonce === null) {
        setObjectText(fallbackObject);
        return;
      }

      if (objectId === "") {
        setObjectText("—");
        widgetLog("object fetch skipped", { reason: "missing objectId" });
        return;
      }

      if (!getObjectUrl) {
        setObjectText("—");
        widgetLog("object fetch skipped", { reason: "missing getObjectUrl" });
        return;
      }

      const text = await loadObject(objectId, nonce);
      if (isCurrentOpen()) {
        setObjectText(text ?? OBJECT_LOAD_ERROR);
      }
    } catch (error) {
      if (!isCurrentOpen()) {
        return;
      }

      widgetLog("object fetch error", describeError(error));
      setObjectText(fallbackObject);
    } finally {
      if (isCurrentOpen()) {
        widgetLog("openFeedback sent", sdk.openFeedback(message ? message.messageId : undefined));
      }
    }
  }

  function validateObjectState(_nextState, _diffMap) {
    // TODO: добавьте проверку состояния/изменений документа под бизнес-логику решения.
    // При valid: false message обязателен (до 100 символов) — его хост покажет пользователю при сохранении.
    // Пример:
    // if (typeof _nextState.description === "string" && _nextState.description.trim() === "") {
    //   return { valid: false, message: "Заполните комментарий к документу" };
    // }
    return { valid: true, message: "" };
  }

  // Open (и иногда Change) приходят до подписки — js-widget-sdk ≥ 1.4 доигрывает их позднему подписчику.
  // Open запускает подготовку (контекст + загрузка объекта) и шлет OpenFeedback в конце; Change отвечает сразу.
  sdk.onOpen((message) => {
    objectState = {};
    void handleOpen(message);
  });

  sdk.onOpenPopup((message) => widgetLog("Event: OpenPopup", message));
  sdk.onChange((message) => {
    widgetLog("Event: Change", message);

    const nextState =
      message && message.objectState && typeof message.objectState === "object" ? message.objectState : {};
    const diffMap = diffs(objectState, nextState);
    widgetLog("Event: Change (diff)", formatDiffs(diffMap));
    objectState = nextState;

    const { valid, message: validationMessage } = validateObjectState(nextState, diffMap);
    widgetLog(
      "validationFeedback sent",
      sdk.validationFeedback(valid, validationMessage, message ? message.messageId : undefined)
    );
  });
  sdk.onSave((message) => widgetLog("Event: Save", message));

  document.getElementById("btnSelectFolder").addEventListener("click", async () => {
    try {
      const res = await sdk.selectGoodFolder();
      widgetLog("selectGoodFolder response", res);
    } catch (e) {
      widgetLog("selectGoodFolder error", { message: e.message, name: e.name });
    }
  });

  document.getElementById("btnNavigate").addEventListener("click", async () => {
    const path = document.getElementById("navigatePath").value.trim() || "/";

    try {
      const res = await sdk.navigateTo(path, "blank");
      widgetLog("navigateTo response", res);
    } catch (e) {
      widgetLog("navigateTo error", { message: e.message, name: e.name });
    }
  });

  document.getElementById("btnDialog").addEventListener("click", async () => {
    const text = document.getElementById("dialogText").value.trim() || "Dialog";
    const buttonsPayload = parseMaybeJson(document.getElementById("dialogButtons").value);

    try {
      const normalizedButtons = Array.isArray(buttonsPayload)
        ? buttonsPayload
        : buttonsPayload && Array.isArray(buttonsPayload.buttons)
          ? buttonsPayload.buttons
          : undefined;
      const res = await sdk.showDialog(text, normalizedButtons);

      widgetLog("showDialog response", res);
    } catch (e) {
      widgetLog("showDialog error", { message: e.message, name: e.name });
    }
  });

  document.getElementById("btnSetDirty").addEventListener("click", () => {
    const res = sdk.setDirty();
    widgetLog("setDirty sent", res);
  });

  document.getElementById("btnClearDirty").addEventListener("click", () => {
    const res = sdk.clearDirty();
    widgetLog("clearDirty sent", res);
  });

  document.getElementById("btnValidation").addEventListener("click", () => {
    const payload = parseMaybeJson(document.getElementById("validationPayload").value);

    let valid = false;
    let message = undefined;
    let changeMessageId = undefined;

    if (payload && typeof payload === "object" && !Array.isArray(payload)) {
      if (payload.valid !== undefined) {
        valid = payload.valid;
      }

      if (payload.message !== undefined) {
        message = payload.message;
      }

      if (payload.changeMessageId !== undefined) {
        changeMessageId = payload.changeMessageId;
      }

      if (payload.correlationId !== undefined) {
        changeMessageId = payload.correlationId;
      }
    } else if (payload !== undefined) {
      message = String(payload);
    }

    const res = sdk.validationFeedback(valid, message, changeMessageId);
    widgetLog("validationFeedback sent", res);
  });

  document.getElementById("btnUpdate").addEventListener("click", async () => {
    const payload = parseMaybeJson(document.getElementById("updatePayload").value);

    try {
      const res = await sdk.update(payload);
      widgetLog("update response", res);
    } catch (e) {
      widgetLog("update error", { message: e.message, name: e.name });
    }
  });

  document.getElementById("btnShowPopup").addEventListener("click", async () => {
    const name = document.getElementById("popupName").value.trim() || "popup";
    const params = parseMaybeJson(document.getElementById("popupParams").value);

    try {
      const res = await sdk.showPopup(name, params);
      widgetLog("showPopup response", res);
    } catch (e) {
      widgetLog("showPopup error", { message: e.message, name: e.name });
    }
  });

  document.getElementById("btnClosePopup").addEventListener("click", () => {
    const res = sdk.closePopup({ ok: true });
    widgetLog("closePopup sent", res);
  });
}());
