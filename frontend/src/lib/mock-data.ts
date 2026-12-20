// TEMPORARY demo data. Replace each export with an API call to the FastAPI backend.

export const metrics = [
  { label: "Total candidates", value: "2,840", change: "+12.8%", positive: true, icon: "users" },
  { label: "Emails sent", value: "1,264", change: "+8.2%", positive: true, icon: "send" },
  { label: "Delivery rate", value: "98.6%", change: "+2.4%", positive: true, icon: "check" },
  { label: "Pending reviews", value: "184", change: "-5.3%", positive: false, icon: "clock" },
];

export const emailActivity = [
  { day: "Mon", delivered: 42, opened: 29 },
  { day: "Tue", delivered: 64, opened: 44 },
  { day: "Wed", delivered: 50, opened: 34 },
  { day: "Thu", delivered: 78, opened: 53 },
  { day: "Fri", delivered: 60, opened: 41 },
  { day: "Sat", delivered: 92, opened: 63 },
  { day: "Sun", delivered: 72, opened: 49 },
];

export const pipeline = [
  { name: "Shortlisted", value: 840, color: "#67e8f9" },
  { name: "Under review", value: 1240, color: "#3b82f6" },
  { name: "Other stages", value: 760, color: "#a78bfa" },
];

export const campaigns = [
  { id: "1", name: "Software Engineer Recruitment", audience: "Engineering", sent: 420, delivered: "99.2%", status: "Completed" },
  { id: "2", name: "Graduate Trainee Programme", audience: "Fresh graduates", sent: 310, delivered: "98.1%", status: "Completed" },
  { id: "3", name: "Data Analyst Applications", audience: "Analytics", sent: 186, delivered: "97.8%", status: "Sending" },
];

export const activities = [
  { id: "1", title: "Campaign completed", detail: "Software Engineer Recruitment", time: "12 minutes ago", icon: "check" },
  { id: "2", title: "New candidates imported", detail: "86 records from candidate_list.xlsx", time: "48 minutes ago", icon: "users" },
  { id: "3", title: "Delivery issue detected", detail: "4 emails could not be delivered", time: "1 hour ago", icon: "alert" },
];
