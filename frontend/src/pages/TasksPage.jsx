/** "All Tasks" for admins, "My Tasks" for employees: every task across projects. */
import TaskList from "../components/TaskList.jsx";
import { useAuth } from "../context/AuthContext.jsx";

// Reuses TaskList without a project, so it lists tasks from every project.
export default function TasksPage() {
  const { isAdmin } = useAuth();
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
    </div>
  );
}
