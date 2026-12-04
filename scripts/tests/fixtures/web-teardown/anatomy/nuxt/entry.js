const app=createSSRApp(Root);app.use(router);
createSSRApp(Root).use(router).use(store).mount("#__nuxt");
