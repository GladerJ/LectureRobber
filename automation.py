import json
def build_entry_detection_script(keyword):
    keyword_json = json.dumps(keyword, ensure_ascii=False)
    return ENTRY_DETECTION_SCRIPT.replace("KEYWORD_JSON", keyword_json)
def build_fill_script(fill_rules, radio_values):
    fill_rules_json = json.dumps(fill_rules, ensure_ascii=False)
    radio_values_json = json.dumps(radio_values, ensure_ascii=False)
    return (
        FILL_SCRIPT.replace("FILL_RULES_JSON", fill_rules_json)
        .replace("RADIO_VALUES_JSON", radio_values_json)
    )
ENTRY_DETECTION_SCRIPT = """
(() => {
  const keyword = KEYWORD_JSON;
  const normalize = (text) => String(text || "").replace(/\\s+/g, "");
  const isVisible = (element) => {
    if (!element || !element.isConnected) return false;
    const style = window.getComputedStyle(element);
    if (style.display === "none" || style.visibility === "hidden") return false;
    const rects = element.getClientRects();
    return rects.length > 0 && Array.from(rects).some((rect) => rect.width > 0 && rect.height > 0);
  };
  const elementText = (element) => [
    element.innerText,
    element.value,
    element.getAttribute("aria-label"),
    element.getAttribute("title")
  ].join(" ").replace(/\\s+/g, " ").trim();
  const isEntryText = (element) => {
    const text = normalize(elementText(element));
    const key = normalize(keyword);
    if (!text || !text.includes(key)) return false;
    if ((text.includes("填答者协议") || text.includes("隐私条款")) && text !== key) return false;
    return text === key || text.length <= Math.max(key.length + 20, 36);
  };
  const selectors = [
    "button",
    "a",
    "input[type='button']",
    "input[type='submit']",
    "[role='button']",
    "[onclick]",
    ".btn",
    ".button",
    ".van-button",
    ".weui-btn",
    ".layui-btn"
  ];
  const clickableSelectors = selectors.join(",");
  const explicitCandidates = Array.from(document.querySelectorAll(clickableSelectors));
  let target = explicitCandidates.find((element) => {
    if (!isVisible(element)) return false;
    return isEntryText(element);
  });
  if (!target) {
    const textMatches = Array.from(document.querySelectorAll("body *")).filter((element) => {
      if (!isVisible(element)) return false;
      return isEntryText(element);
    });
    const scored = textMatches.map((element) => {
      const rect = element.getBoundingClientRect();
      const style = window.getComputedStyle(element);
      const clickable = element.closest(clickableSelectors);
      const exact = normalize(elementText(element)) === normalize(keyword) ? 0 : 500;
      const roleScore = clickable ? 0 : 1000;
      const pointerScore = style.cursor === "pointer" ? 0 : 200;
      const area = Math.max(1, rect.width * rect.height);
      return {
        element: clickable || element,
        text: elementText(clickable || element),
        score: exact + roleScore + pointerScore + area
      };
    }).sort((a, b) => a.score - b.score);
    target = scored.length ? scored[0].element : null;
  }
  if (!target) {
    return { found: false, clicked: false, keyword, href: location.href };
  }
  const text = elementText(target).slice(0, 120);
  target.scrollIntoView({ block: "center", inline: "center" });
  const rect = target.getBoundingClientRect();
  const x = rect.left + rect.width / 2;
  const y = rect.top + rect.height / 2;
  const pointTarget = document.elementFromPoint(x, y) || target;
  const ancestors = [];
  let node = target;
  for (let depth = 0; node && node !== document.body && depth < 6; depth += 1, node = node.parentElement) {
    ancestors.push(node);
  }
  const clickTargets = Array.from(new Set([
    pointTarget,
    pointTarget.closest(clickableSelectors),
    target,
    target.closest(clickableSelectors),
    ...ancestors
  ].filter(Boolean)));
  const options = { bubbles: true, cancelable: true, view: window };
  for (const element of clickTargets) {
    const eventOptions = { ...options, clientX: x, clientY: y };
    element.dispatchEvent(new MouseEvent("mouseover", eventOptions));
    element.dispatchEvent(new MouseEvent("mousemove", eventOptions));
    element.dispatchEvent(new MouseEvent("mousedown", eventOptions));
    element.dispatchEvent(new MouseEvent("mouseup", eventOptions));
    element.click();
  }
  return {
    found: true,
    clicked: true,
    keyword,
    text,
    tag: target.tagName.toLowerCase(),
    className: String(target.className || ""),
    href: location.href
  };
})();
"""
FILL_SCRIPT = """
(() => {
  const fillRules = FILL_RULES_JSON;
  const radioValues = RADIO_VALUES_JSON;
  const normalize = (text) => String(text || "").replace(/\\s+/g, "");
  const isVisible = (element) => {
    if (!element || !element.isConnected) return false;
    const style = window.getComputedStyle(element);
    if (style.display === "none" || style.visibility === "hidden") return false;
    const rects = element.getClientRects();
    return rects.length > 0 && Array.from(rects).some((rect) => rect.width > 0 && rect.height > 0);
  };
  const readableText = (text) => String(text || "").replace(/\\s+/g, " ").trim();
  const controlContext = (element) => {
    const parts = [];
    if (element.labels) {
      Array.from(element.labels).forEach((label) => parts.push(label.innerText || label.textContent || ""));
    }
    ["placeholder", "aria-label", "name", "id", "title"].forEach((attr) => {
      parts.push(element.getAttribute(attr) || "");
    });
    const container = element.closest(
      ".field, .div_question, .question, .ui-field-contain, .form-group, .ant-form-item, li, tr"
    );
    if (container) {
      parts.push(container.innerText || container.textContent || "");
    } else {
      let node = element.parentElement;
      for (let depth = 0; node && depth < 4; depth += 1, node = node.parentElement) {
        parts.push(node.innerText || node.textContent || "");
      }
    }
    return readableText(parts.join(" "));
  };
  const isTextControl = (element) => {
    if (!element || element.disabled || element.readOnly || !isVisible(element)) return false;
    const tag = element.tagName.toLowerCase();
    if (tag === "textarea") return true;
    if (element.isContentEditable) return true;
    if (tag !== "input") return false;
    const type = (element.getAttribute("type") || "text").toLowerCase();
    return ["", "text", "search", "email", "number", "tel", "url"].includes(type);
  };
  const setControlValue = (element, value) => {
    const text = String(value ?? "");
    const oldValue = element.isContentEditable ? element.textContent : element.value;
    if (oldValue === text) return "unchanged";
    element.focus();
    if (element.isContentEditable) {
      element.textContent = text;
    } else {
      const tag = element.tagName.toLowerCase();
      const prototype = tag === "textarea" ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
      const descriptor = Object.getOwnPropertyDescriptor(prototype, "value");
      if (descriptor && descriptor.set) {
        descriptor.set.call(element, text);
      } else {
        element.value = text;
      }
    }
    let inputEvent;
    try {
      inputEvent = new InputEvent("input", { bubbles: true, inputType: "insertText", data: text });
    } catch (_error) {
      inputEvent = new Event("input", { bubbles: true });
    }
    element.dispatchEvent(inputEvent);
    element.dispatchEvent(new Event("change", { bubbles: true }));
    return "filled";
  };
  const isAgreementText = (text) => {
    const normalized = normalize(text);
    if (!normalized) return false;
    const hasAgreement = normalized.includes("协议") || normalized.includes("隐私") || normalized.includes("条款");
    const hasConsent = normalized.includes("同意") || normalized.includes("已阅读") || normalized.includes("阅读并");
    return hasAgreement && hasConsent;
  };
  const elementText = (element) => [
    element.innerText,
    element.value,
    element.getAttribute("aria-label"),
    element.getAttribute("title")
  ].join(" ").replace(/\\s+/g, " ").trim();
  const checkboxContext = (element) => {
    const parts = [];
    if (element.labels) {
      Array.from(element.labels).forEach((label) => parts.push(label.innerText || ""));
    }
    ["aria-label", "name", "id", "title", "class"].forEach((attr) => {
      parts.push(element.getAttribute(attr) || "");
    });
    let node = element.parentElement;
    for (let depth = 0; node && depth < 4; depth += 1, node = node.parentElement) {
      parts.push(node.innerText || "");
    }
    return readableText(parts.join(" "));
  };
  const dispatchCheckEvents = (element) => {
    element.dispatchEvent(new Event("input", { bubbles: true }));
    element.dispatchEvent(new Event("change", { bubbles: true }));
  };
  const checkInput = (input) => {
    if (!input || input.disabled) return null;
    if (input.checked) return "already";
    try {
      input.focus();
    } catch (_error) {
    }
    try {
      input.click();
    } catch (_error) {
    }
    if (!input.checked) {
      input.checked = true;
      dispatchCheckEvents(input);
    }
    return input.checked ? "checked" : "clicked";
  };
  const clickLikeUser = (element) => {
    if (!element) return;
    const rect = element.getBoundingClientRect();
    const x = rect.left + rect.width / 2;
    const y = rect.top + rect.height / 2;
    const options = { bubbles: true, cancelable: true, view: window, clientX: x, clientY: y };
    element.dispatchEvent(new MouseEvent("mouseover", options));
    element.dispatchEvent(new MouseEvent("mousemove", options));
    element.dispatchEvent(new MouseEvent("mousedown", options));
    element.dispatchEvent(new MouseEvent("mouseup", options));
    element.click();
  };
  const checkboxishSelector = [
    "input[type='checkbox']",
    "[role='checkbox']",
    ".checkbox",
    ".check",
    ".jqcheck",
    ".jqCheckbox",
    ".van-checkbox",
    ".weui-cells_checkbox",
    ".layui-form-checkbox",
    ".ant-checkbox",
    ".el-checkbox",
    ".agree",
    ".agreement"
  ].join(",");
  const findNearbyCheckbox = (element) => {
    let node = element;
    for (let depth = 0; node && node !== document.body && depth < 5; depth += 1, node = node.parentElement) {
      const checkbox = node.querySelector && node.querySelector(checkboxishSelector);
      if (checkbox) return checkbox;
      const previous = node.previousElementSibling;
      if (previous) {
        const previousCheckbox = previous.matches(checkboxishSelector) ? previous : previous.querySelector(checkboxishSelector);
        if (previousCheckbox) return previousCheckbox;
      }
      const next = node.nextElementSibling;
      if (next) {
        const nextCheckbox = next.matches(checkboxishSelector) ? next : next.querySelector(checkboxishSelector);
        if (nextCheckbox) return nextCheckbox;
      }
    }
    return null;
  };
  const controlIsChecked = (element) => {
    if (!element) return false;
    if (element.tagName && element.tagName.toLowerCase() === "input") return Boolean(element.checked);
    const aria = element.getAttribute("aria-checked");
    if (aria) return aria === "true";
    const className = String(element.className || "");
    return /checked|selected|active/.test(className);
  };
  const checkCustomControl = (element) => {
    if (!element) return null;
    if (element.tagName && element.tagName.toLowerCase() === "input") return checkInput(element);
    if (controlIsChecked(element)) return "already";
    clickLikeUser(element);
    return controlIsChecked(element) ? "checked" : "clicked";
  };
  const autoCheckAgreements = () => {
    const results = [];
    const seen = new Set();
    const record = (element, context, status) => {
      if (!element || seen.has(element)) return;
      seen.add(element);
      results.push({
        status,
        context: readableText(context).slice(0, 120)
      });
    };
    Array.from(document.querySelectorAll("input[type='checkbox']")).forEach((input) => {
      const context = checkboxContext(input);
      if (!isAgreementText(context)) return;
      const status = checkInput(input);
      if (status) record(input, context, status);
    });
    const textMatches = Array.from(document.querySelectorAll("body *"))
      .filter((element) => isVisible(element))
      .map((element) => ({ element, text: elementText(element) }))
      .filter((item) => isAgreementText(item.text) && normalize(item.text).length <= 180)
      .sort((a, b) => normalize(a.text).length - normalize(b.text).length);
    textMatches.forEach(({ element, text }) => {
      const checkbox = findNearbyCheckbox(element);
      if (checkbox) {
        const status = checkCustomControl(checkbox);
        if (status) record(checkbox, text, status);
        return;
      }
      const label = element.closest("label");
      if (label) {
        const status = controlIsChecked(label) ? "already" : "clicked";
        clickLikeUser(label);
        record(label, text, status);
      }
    });
    const checked = results.filter((item) => item.status === "checked" || item.status === "clicked").length;
    const already = results.filter((item) => item.status === "already").length;
    return { found: results.length, checked, already, items: results };
  };
  const findForElement = (root, id) => {
    if (!id) return null;
    return Array.from(root.querySelectorAll("[for]")).find((element) => element.getAttribute("for") === id) || null;
  };
  const radioOptionText = (option) => {
    const parts = [];
    if (option.label) parts.push(option.label.innerText || option.label.textContent || "");
    if (option.wrapper) parts.push(option.wrapper.innerText || option.wrapper.textContent || "");
    if (option.input) {
      parts.push(option.input.value || "");
      ["aria-label", "title"].forEach((attr) => parts.push(option.input.getAttribute(attr) || ""));
    }
    if (option.control && option.control !== option.input) {
      parts.push(elementText(option.control));
    }
    return readableText(parts.join(" "));
  };
  const radioControlIsSelected = (option) => {
    if (option.input) return Boolean(option.input.checked);
    const element = option.control || option.wrapper;
    if (!element) return false;
    const aria = element.getAttribute("aria-checked") || element.getAttribute("aria-selected");
    if (aria) return aria === "true";
    return /checked|selected|active/.test(String(element.className || ""));
  };
  const dispatchRadioEvents = (input) => {
    if (!input) return;
    input.dispatchEvent(new Event("input", { bubbles: true }));
    input.dispatchEvent(new Event("change", { bubbles: true }));
  };
  const chooseRadioOption = (option) => {
    if (radioControlIsSelected(option)) return "already";
    const clickTargets = [
      option.label,
      option.control,
      option.wrapper,
      option.input
    ].filter(Boolean);
    Array.from(new Set(clickTargets)).forEach(clickLikeUser);
    if (radioControlIsSelected(option)) return "selected";
    if (option.input && !option.input.disabled) {
      option.input.checked = true;
      dispatchRadioEvents(option.input);
      return option.input.checked ? "selected" : "clicked";
    }
    return "clicked";
  };
  const radioOptions = (question) => {
    const options = [];
    const seen = new Set();
    const pushOption = (option) => {
      const key = option.input || option.control || option.wrapper;
      if (!key || seen.has(key)) return;
      seen.add(key);
      options.push(option);
    };
    Array.from(question.querySelectorAll("input[type='radio']")).forEach((input) => {
      const label = findForElement(question, input.id);
      const wrapper = input.closest(".ui-radio, label, .van-radio, .ant-radio-wrapper, .el-radio, li, tr, div") || label || input.parentElement;
      const control = input.closest(".jqradiowrapper") || (wrapper && wrapper.querySelector(".jqradio, [role='radio'], .van-radio, .ant-radio, .el-radio__input")) || input;
      pushOption({ input, label, wrapper, control });
    });
    Array.from(question.querySelectorAll("[role='radio'], .ui-radio, .van-radio, .ant-radio-wrapper, .el-radio")).forEach((control) => {
      const input = control.querySelector && control.querySelector("input[type='radio']");
      const label = input ? findForElement(question, input.id) : null;
      pushOption({
        input,
        label,
        wrapper: control,
        control
      });
    });
    return options;
  };
  const radioQuestions = () => {
    const primarySelectors = ".field, .div_question, .question, .ui-field-contain, .form-group, .ant-form-item";
    let questions = Array.from(document.querySelectorAll(primarySelectors))
      .filter((element) => radioOptions(element).length > 0);
    if (!questions.length) {
      questions = Array.from(document.querySelectorAll("li, tr, fieldset, section, article"))
        .filter((element) => radioOptions(element).length > 0);
    }
    return questions;
  };
  const selectRadioAnswers = () => {
    const results = [];
    let selected = 0;
    let already = 0;
    const usedQuestions = new Set();
    const questions = radioQuestions();
    radioValues.forEach((value) => {
      const normalizedValue = normalize(value);
      if (!normalizedValue) return;
      let matchedQuestion = null;
      let matchedOption = null;
      for (const question of questions) {
        if (usedQuestions.has(question)) continue;
        const option = radioOptions(question).find((item) => normalize(radioOptionText(item)).includes(normalizedValue));
        if (option) {
          matchedQuestion = question;
          matchedOption = option;
          break;
        }
      }
      if (!matchedOption) {
        results.push({
          value: String(value ?? ""),
          status: "missing_option",
          option: ""
        });
        return;
      }
      const status = chooseRadioOption(matchedOption);
      usedQuestions.add(matchedQuestion);
      if (status === "already") {
        already += 1;
      } else {
        selected += 1;
      }
      results.push({
        value: String(value ?? ""),
        status,
        option: radioOptionText(matchedOption).slice(0, 100)
      });
    });
    return { matched: results.length, selected, already, items: results };
  };
  const controls = Array.from(document.querySelectorAll("input, textarea, [contenteditable='true']")).filter(isTextControl);
  const items = [];
  let filled = 0;
  controls.forEach((element) => {
    const context = controlContext(element);
    const match = fillRules.find((rule) => normalize(rule.key) && normalize(context).includes(normalize(rule.key)));
    if (!match) return;
    const status = setControlValue(element, match.value);
    if (status === "filled") filled += 1;
    items.push({
      key: match.key,
      value: String(match.value ?? ""),
      status,
      context: context.slice(0, 100)
    });
  });
  const radio = selectRadioAnswers();
  const agreement = autoCheckAgreements();
  return { controls: controls.length, matched: items.length, filled, items, radio, agreement, href: location.href };
})();
"""
