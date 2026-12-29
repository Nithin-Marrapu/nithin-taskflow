/**
 * Issues page: every issue the user can see, across active projects.
 * Admins see all; employees see issues in projects where they have tasks,
 * plus issues they raised or were assigned.
 */
import IssueList from "../components/IssueList.jsx";
import { useAuth } from "../context/AuthContext.jsx";

export default function IssuesPage() {
  const { isAdmin } = useAuth();
  return (
    <div>
      <div className="page-header">
        <div>
          <h1>Issues</h1>
          <p className="muted">
            {isAdmin
              ? "Problems raised in every project, most urgent first."
              : "Problems raised in your projects. Report one when something blocks your work."}
          </p>
        </div>
      </div>
      <IssueList />
    </div>
  );
}
