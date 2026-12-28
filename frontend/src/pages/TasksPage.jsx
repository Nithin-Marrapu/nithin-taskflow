/**
 * "All Tasks" for admins, "My Tasks" for employees: every task across projects.
 * A link like /admin/tasks?task=42 (used by Teams messages) opens that task straight away.
 */
import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";

import { tasksApi } from "../api/index.js";
import TaskDetailModal from "../components/TaskDetailModal.jsx";
import TaskList from "../components/TaskList.jsx";
import { useAuth } from "../context/AuthContext.jsx";

// Reuses TaskList without a project, so it lists tasks from every project.
export default function TasksPage() {
  const { isAdmin } = useAuth();
  const [params, setParams] = useSearchParams();
  const [linked, setLinked] = useState(null); // the task named in ?task=

  useEffect(() => {
    const id = params.get("task");
    if (id) tasksApi.get(id).then(setLinked).catch(() => setLinked(null));
  }, [params]);

  const closeLinked = () => {
    setLinked(null);
    setParams({}, { replace: true }); // drop ?task= so a refresh doesn't reopen it
  };

  return (
    <div>
      <div className="page-header">
        <div>
          <h1>{isAdmin ? "All tasks" : "My tasks"}</h1>
          <p className="muted">
            {isAdmin ? "Search and filter tasks across every project." : "Everything assigned to you. Update the status as you work."}
          </p>
        </div>
      </div>
      <TaskList showProjectColumn />
      {linked && <TaskDetailModal task={linked} onClose={closeLinked} />}
    </div>
  );
}
