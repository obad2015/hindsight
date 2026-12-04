import moment from "moment";

export const formatDate = (d: Date) => moment(d).format("D MMM YYYY");
