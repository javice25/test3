export const IS_STAGING_REVIEW =
  import.meta.env.MODE === "staging" ||
  import.meta.env.VITE_APP_ENV === "staging";
