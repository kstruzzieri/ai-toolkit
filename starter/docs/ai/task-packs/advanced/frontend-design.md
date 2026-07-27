# Pack: Frontend Design

Use this pack to design or implement frontend UI that fits the product instead of repeating generic generated patterns. Preserve accessibility, existing conventions, and real data behavior.

---

## Inputs

- **Task**: the route, component, or flow to create or change.
- **Success criteria**: required behavior and content.
- **References**: current screenshots, design files, brand guidance, or comparable product surfaces.
- **Target environments**: supported viewport sizes, browsers, and input methods.

## Required context

1. `docs/ai/PROJECT-CONTEXT.md`, `docs/ai/ai-kit.yaml`, and `docs/ai/safety-rules.md` when present.
2. The existing design system: tokens, typography, colors, spacing, icons, and reusable components.
3. The existing component library and installed dependencies. Reuse them before creating replacements.
4. The current implementation, neighboring screens, data contracts, and loading/error/empty states.
5. Product context: audience, task frequency, information priority, and desired tone.

## Prompt

```text
Design and implement the requested frontend change.

Task: {{ route, component, or flow to create or change }}
Success criteria: {{ required behavior and content }}
References: {{ screenshots, design files, brand guidance, comparable surfaces, or `none` }}
Target environments: {{ supported viewport sizes, browsers, and input methods }}

1. Inspect the existing design system, existing component library, neighboring UI, and product context before choosing a direction.
2. State the visual direction in one or two sentences, tied to the product and user task. Do not invent a brand or redesign unrelated surfaces.
3. Reuse existing components, tokens, assets, and dependencies. Add a dependency only when the current stack cannot meet a required behavior.
4. Build clear hierarchy through content, spacing, typography, color, and composition. Avoid default generated patterns such as decorative dashboard copy, gratuitous glass panels, arbitrary gradients, fake charts, and repeated card grids unless the product requires them.
5. Use semantic HTML and preserve accessibility: keyboard operation, visible focus, labels, contrast, reduced motion, and appropriate announcements. Meet WCAG AA unless the project requires a stronger standard.
6. Do not invent production data, metrics, testimonials, or service responses. Represent missing data with honest loading, empty, or error states.
7. Make the result responsive at the declared target sizes. Keep the implementation proportional to the requested change.
8. Perform visual verification by rendering the changed UI, checking representative viewport sizes, and exercising key interactions. Run the repository's frontend checks.

Return the implemented change plus a concise summary of the direction, reused primitives, and verification evidence.
```

## Expected output

- A focused implementation using the project's real component and data paths.
- A coherent visual direction specific to the product, with no filler content.
- Accessible loading, error, empty, focus, keyboard, and responsive behavior.
- A short verification summary naming the checks and viewport sizes exercised.

## Verification steps

1. Run the configured formatter, linter, type checker, tests, and production build.
2. Compare the rendered result with its neighboring surfaces and supplied references.
3. Test keyboard navigation, focus visibility, reduced motion, and text contrast.
4. Check narrow, typical, and wide viewports for overflow and broken hierarchy.
5. Confirm every displayed value comes from a real input, service, calculation, or explicit domain constant.

## Escalation triggers

- Brand or product context is missing and the choice would materially change the design.
- The request requires replacing the design system or adding a production dependency.
- Required data contracts are unavailable or would need fabricated content.
- The change touches a sensitive path, authentication flow, payment flow, or regulated data.
