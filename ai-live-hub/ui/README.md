# Hub Web UI components

The Hub keeps serving its UI from `ai-live-hub/static` through FastAPI. Vue 3
is used only to build browser assets; no Node process is needed when running
the Hub.

To rebuild the component bundle after changing files under `src`:

```powershell
npm.cmd install --prefix ai-live-hub\ui
npm.cmd --prefix ai-live-hub\ui run build
```

The build writes `app.js` and `app.css` to `ai-live-hub/static/ui-assets`.
Those generated files are checked in so normal Hub startup works without
installing Node dependencies. Existing Hub endpoints, inline operational
handlers, DOM IDs and model configuration remain owned by the original page
and backend. Vue components enhance navigation, status presentation and
preserved panel/form/log wrappers without moving model assets or changing
configuration.
