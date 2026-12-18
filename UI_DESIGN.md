# InsureOps AI — UI design notes

InsureOps AI is an independent, synthetic-data prototype, not an official insurer service. The interface separates the policy conversation from the employee workflow and makes evidence and human review visible.

## Design approach

A dark, neutral palette, restrained accent colour, thin borders, readable text and predictable spacing create a focused operational workspace. The landing diagram is illustrative; actual agent progress must use server events. Use semantic buttons, labelled fields, keyboard-visible focus, responsive layouts and reduced-motion preferences. Avoid invented activity, success states, metrics or claim decisions. Customer answers are buffered until the backend validates them; progress events should not be labelled as token streaming.

Lightweight CSS transitions and native SVG can express an illustrative architecture, status progression and hover/focus feedback without an additional animation runtime. No animation package or third-party component code from the reviewed repositories is included merely to reproduce those effects. Animated decorative content should not interfere with interaction; respect prefers-reduced-motion.

## Reference review

The following repositories were checked at their linked GitHub pages, including README descriptions, linked documentation/examples where visible, and displayed license information. They were evaluated for suitability, not exhaustively audited or copied. Availability and licenses may change; check the license at the revision actually used before adopting any code. No third-party code from these references was copied into this project.

| Resource | Repository license shown | Relevance and decision |
|---|---|---|
| [affectUI](https://github.com/flohoeller/affectui) | MIT | React agent-interface components for tool calls, traces and approvals are a useful interaction reference. A custom status display fits the existing JavaScript stack without copying components. Its repository also lists an agent skill, which was not installed or invoked. |
| [Motion](https://github.com/motiondivision/motion) | MIT | React gestures, layout transitions and animation primitives. A small set of transitions can use CSS without adding a library. |
| [Anime.js](https://github.com/juliangarnier/anime) | MIT | General DOM, SVG and canvas animation engine. Native CSS and SVG are adequate for a small accessible workflow illustration. |
| [Remotion skills](https://github.com/remotion-dev/skills) | No root repository license identified in the repository listing; unverified | Agent skills for producing Remotion video, not an application UI component. Neither the skills nor Remotion are installed. Verify applicable terms before future use. |
| [Lottie Web](https://github.com/airbnb/lottie-web) | MIT | Renders pre-authored animation assets. No After Effects asset or playback runtime is needed for a lightweight diagram. |
| [Manim Community](https://github.com/ManimCommunity/manim) | MIT, with two copyright notices | Python mathematical video rendering rather than interactive React UI. Not needed for this application. |
| [Motion Canvas](https://github.com/motion-canvas/motion-canvas) | MIT | TypeScript vector animation authoring and editor; useful for video sequences but unnecessary for small interactive product states. |
| [Konva](https://github.com/konvajs/konva) | MIT | Interactive canvas scene graphs for editors and diagram manipulation. A fixed, accessible SVG diagram does not require a canvas engine. |
| [Two.js](https://github.com/jonobr1/two.js) | MIT | Renderer-independent 2D drawing for SVG, canvas and WebGL. A static diagram does not justify another rendering abstraction. |
| [gifenc](https://github.com/mattdesl/gifenc) | MIT | GIF encoding; no export-to-GIF requirement exists. |
| [Shifty](https://github.com/jeremyckahn/shifty) | MIT | Low-level TypeScript tweening engine. CSS transitions are sufficient for current interactions. |
| [LUME](https://github.com/lume/lume) | MIT | GPU-powered 2D/3D experiences. Three-dimensional rendering adds no meaning to the insurance workflow. |
| [TweenJS](https://github.com/CreateJS/TweenJS) | MIT | Numeric and CSS tweening, especially useful within CreateJS. Not required for simple transitions. |
| [Ola](https://github.com/franciscop/ola) | MIT | Numeric interpolation for changing values. No animated numerical dashboards are needed; show actual figures directly. |

## Integration boundaries

The frontend uses the existing FastAPI endpoints and event names. Policy source metadata and citations are supplied by the backend rather than manufactured in the browser. Conversation identifiers are stored on the browser for this prototype; they are not user authentication. The team portal may present only capabilities implemented by its backend and must label synthetic data clearly. The backend does not provide fully verified eligibility decisions or payout estimates; the interface must not imply that it does. Treat API errors and missing capabilities as explicit states.

The backend buffers generated answers until validation, so visual progress shows workflow stages rather than promising token-by-token output. Browser-side code must never contain OpenAI credentials, Supabase secret/service-role keys, or database credentials. Upload and claim examples are synthetic only.
