const target = process.argv[2];
if (!process.env.DEPLOY_TOKEN) {
  console.error("DEPLOY_TOKEN is not set");
  process.exit(1);
}
console.log(`deploying to ${target} (dry run)`);
