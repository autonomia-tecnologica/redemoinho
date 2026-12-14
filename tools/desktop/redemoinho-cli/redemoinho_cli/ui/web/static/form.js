export function form(card, section, context) {
  const grid = context.element("div", undefined, "fields");
  const inputs = section.fields.map((field) => {
    const label = context.element("label", field.label);
    const input = context.element(field.type === "select" ? "select" : "input");
    if (field.type === "select") {
      for (const option of field.options) {
        const item = context.element("option", option.label);
        item.value = option.value;
        input.append(item);
      }
      input.onchange = () => { context.values[field.key] = input.value; context.changed(); };
    } else {
      Object.assign(input, { type: "number", min: field.min, max: field.max, step: field.step });
      input.onchange = () => { context.values[field.key] = Number(input.value); context.changed(); };
    }
    label.append(input);
    grid.append(label);
    return [field.key, input];
  });
  card.append(grid);
  return {
    update() {
      for (const [key, input] of inputs) input.value = context.values[key];
    },
  };
}
