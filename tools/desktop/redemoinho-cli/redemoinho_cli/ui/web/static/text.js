export function text(card, section, context) {
  const grid = context.element("div", undefined, "fields");
  const layoutLabel = context.element("label", section.layout.label);
  const select = context.element("select");
  for (const option of section.layout.options) {
    const item = context.element("option", option.label);
    item.value = option.value;
    select.append(item);
  }
  select.onchange = () => {
    context.values[section.layout.key] = select.value;
    context.changed();
  };
  layoutLabel.append(select);
  grid.append(layoutLabel);

  const fieldLabel = context.element("label", section.field.label);
  const input = context.element("textarea");
  input.rows = 8;
  input.placeholder = section.field.placeholder;
  fieldLabel.append(input);
  grid.append(fieldLabel);

  const note = context.element("p", section.labels.note, "note");
  const button = context.element("button", section.action.label, "primary");
  button.type = "button";
  button.onclick = async () => {
    if (!input.value) return;
    button.disabled = true;
    try {
      const result = await context.act(section.action.id, {
        text: input.value,
        layout: context.values[section.layout.key],
      });
      if (result.status === 202) input.value = "";
    } finally {
      button.disabled = false;
    }
  };
  card.append(grid, note, button);
  return {
    update() {
      select.value = context.values[section.layout.key];
    },
  };
}
