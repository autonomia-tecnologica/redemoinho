export function steps(card, section, context) {
  const list = context.element("ol");
  section.steps.forEach((step) => list.append(context.element("li", step)));
  const status = context.element("p", "", "note");
  const warning = context.element("p", "", "warn");
  const button = context.element("button", section.action.label, "primary");
  button.type = "button";
  button.onclick = () => {
    const board = context.state.flash.drive;
    if (window.confirm(`${section.action.confirm}\n${board}`)) context.act(section.action.id);
  };
  card.append(list, status, warning, button);
  const view = {
    update() { view.poll(); },
    poll() {
      const flash = context.state.flash;
      const labels = section.labels;
      let text = flash.drive ? `${labels.found}: ${flash.drive}` : flash.drives ? labels.many : labels.waiting;
      if (flash.state === "writing") text = `${labels.writing} ${flash.done}/${flash.total}`;
      if (flash.state === "written") text = labels.written;
      if (flash.state === "failed") text = labels.failed;
      status.textContent = text;
      warning.textContent = flash.uncommitted ? labels.uncommitted : "";
      button.disabled = !flash.drive || flash.state === "writing";
    },
  };
  return view;
}
