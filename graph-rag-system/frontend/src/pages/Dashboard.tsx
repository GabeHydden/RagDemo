import React, { useState, useEffect } from 'react';
import {
  Grid,
  Paper,
  Typography,
  Card,
  CardContent,
  Box,
  List,
  ListItem,
  ListItemText,
  ListItemIcon,
  Chip,
  CircularProgress,
  Alert,
  LinearProgress,
  Divider,
} from '@mui/material';
import {
  Description as DocumentsIcon,
  Folder as FolderIcon,
  Hub as GraphIcon,
  QueryStats as QueryIcon,
  CheckCircle,
  Error,
  HourglassEmpty,
  InsertDriveFile,
  Psychology,
} from '@mui/icons-material';
import { format } from 'date-fns';
import api from '../config/api';

interface DashboardStats {
  totalDocuments: number;
  totalEnvironments: number;
  totalNodes: number;
  totalQueries: number;
  documentsByStatus: {
    processed: number;
    processing: number;
    pending: number;
    failed: number;
  };
  nodesByType: Record<string, number>;
}

interface RecentDocument {
  id: string;
  filename: string;
  status: string;
  created_at: string;
  nodes_created?: number;
  chunks_created?: number;
}

interface Environment {
  id: string;
  name: string;
  description?: string;
  created_at: string;
  document_count?: number;
  node_count?: number;
}

const Dashboard: React.FC = () => {
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [stats, setStats] = useState<DashboardStats>({
    totalDocuments: 0,
    totalEnvironments: 0,
    totalNodes: 0,
    totalQueries: 0,
    documentsByStatus: {
      processed: 0,
      processing: 0,
      pending: 0,
      failed: 0,
    },
    nodesByType: {},
  });
  const [recentDocuments, setRecentDocuments] = useState<RecentDocument[]>([]);
  const [environments, setEnvironments] = useState<Environment[]>([]);

  useEffect(() => {
    const fetchDashboardData = async () => {
      setLoading(true);
      setError(null);
      
      try {
        // Fetch all data in parallel
        const [documentsRes, environmentsRes] = await Promise.all([
          api.get('/api/v1/documents/'),
          api.get('/api/v1/environments/'),
        ]);

        const documents: RecentDocument[] = documentsRes.data;
        const envs: Environment[] = environmentsRes.data;

        // Calculate stats from documents
        const documentsByStatus = {
          processed: 0,
          processing: 0,
          pending: 0,
          failed: 0,
        };

        let totalNodes = 0;
        let totalChunks = 0;

        documents.forEach(doc => {
          documentsByStatus[doc.status as keyof typeof documentsByStatus]++;
          if (doc.nodes_created) totalNodes += doc.nodes_created;
          if (doc.chunks_created) totalChunks += doc.chunks_created;
        });

        // Get recent documents (last 5)
        const recent = documents
          .sort((a, b) => new Date(b.created_at).getTime() - new Date(a.created_at).getTime())
          .slice(0, 5);

        setStats({
          totalDocuments: documents.length,
          totalEnvironments: envs.length,
          totalNodes: totalNodes,
          totalQueries: 0, // TODO: Implement query tracking
          documentsByStatus,
          nodesByType: {}, // TODO: Fetch from graph API
        });

        setRecentDocuments(recent);
        setEnvironments(envs.slice(0, 5)); // Show first 5 environments
        
      } catch (err) {
        console.error('Failed to fetch dashboard data:', err);
        setError('Failed to load dashboard data');
      } finally {
        setLoading(false);
      }
    };

    fetchDashboardData();
  }, []);

  const StatCard = ({ title, value, icon, color }: any) => (
    <Card sx={{ height: '100%' }}>
      <CardContent>
        <Box display="flex" justifyContent="space-between" alignItems="center">
          <Box>
            <Typography color="textSecondary" gutterBottom variant="body2">
              {title}
            </Typography>
            <Typography variant="h4">{value.toLocaleString()}</Typography>
          </Box>
          <Box sx={{ color }}>
            {icon}
          </Box>
        </Box>
      </CardContent>
    </Card>
  );

  const getStatusIcon = (status: string) => {
    switch (status) {
      case 'processed':
        return <CheckCircle color="success" />;
      case 'processing':
        return <HourglassEmpty color="info" />;
      case 'failed':
        return <Error color="error" />;
      default:
        return <InsertDriveFile color="action" />;
    }
  };

  const getStatusColor = (status: string) => {
    switch (status) {
      case 'processed':
        return 'success';
      case 'processing':
        return 'info';
      case 'failed':
        return 'error';
      default:
        return 'default';
    }
  };

  if (loading) {
    return (
      <Box display="flex" justifyContent="center" alignItems="center" height="60vh">
        <CircularProgress />
      </Box>
    );
  }

  if (error) {
    return (
      <Box p={3}>
        <Alert severity="error">{error}</Alert>
      </Box>
    );
  }

  const totalDocumentsProcessed = stats.documentsByStatus.processed + stats.documentsByStatus.failed;
  const processingProgress = stats.totalDocuments > 0 
    ? (totalDocumentsProcessed / stats.totalDocuments) * 100 
    : 0;

  return (
    <Box>
      <Typography variant="h4" gutterBottom>
        Dashboard
      </Typography>
      
      {/* Main Stats */}
      <Grid container spacing={3} sx={{ mb: 4 }}>
        <Grid item xs={12} sm={6} md={3}>
          <StatCard
            title="Total Documents"
            value={stats.totalDocuments}
            icon={<DocumentsIcon sx={{ fontSize: 40 }} />}
            color="primary.main"
          />
        </Grid>
        <Grid item xs={12} sm={6} md={3}>
          <StatCard
            title="Environments"
            value={stats.totalEnvironments}
            icon={<FolderIcon sx={{ fontSize: 40 }} />}
            color="secondary.main"
          />
        </Grid>
        <Grid item xs={12} sm={6} md={3}>
          <StatCard
            title="Graph Nodes"
            value={stats.totalNodes}
            icon={<GraphIcon sx={{ fontSize: 40 }} />}
            color="success.main"
          />
        </Grid>
        <Grid item xs={12} sm={6} md={3}>
          <StatCard
            title="Queries Made"
            value={stats.totalQueries}
            icon={<QueryIcon sx={{ fontSize: 40 }} />}
            color="warning.main"
          />
        </Grid>
      </Grid>

      {/* Document Processing Status */}
      <Grid container spacing={3} sx={{ mb: 4 }}>
        <Grid item xs={12}>
          <Paper sx={{ p: 3 }}>
            <Typography variant="h6" gutterBottom>
              Document Processing Status
            </Typography>
            <Box sx={{ mb: 2 }}>
              <Box display="flex" justifyContent="space-between" sx={{ mb: 1 }}>
                <Typography variant="body2" color="textSecondary">
                  Progress: {totalDocumentsProcessed} of {stats.totalDocuments} documents
                </Typography>
                <Typography variant="body2" color="textSecondary">
                  {processingProgress.toFixed(0)}%
                </Typography>
              </Box>
              <LinearProgress 
                variant="determinate" 
                value={processingProgress} 
                sx={{ height: 8, borderRadius: 4 }}
              />
            </Box>
            <Grid container spacing={2}>
              <Grid item xs={6} sm={3}>
                <Box textAlign="center">
                  <CheckCircle color="success" sx={{ fontSize: 30 }} />
                  <Typography variant="h6">{stats.documentsByStatus.processed}</Typography>
                  <Typography variant="body2" color="textSecondary">Processed</Typography>
                </Box>
              </Grid>
              <Grid item xs={6} sm={3}>
                <Box textAlign="center">
                  <HourglassEmpty color="info" sx={{ fontSize: 30 }} />
                  <Typography variant="h6">{stats.documentsByStatus.processing}</Typography>
                  <Typography variant="body2" color="textSecondary">Processing</Typography>
                </Box>
              </Grid>
              <Grid item xs={6} sm={3}>
                <Box textAlign="center">
                  <InsertDriveFile color="action" sx={{ fontSize: 30 }} />
                  <Typography variant="h6">{stats.documentsByStatus.pending}</Typography>
                  <Typography variant="body2" color="textSecondary">Pending</Typography>
                </Box>
              </Grid>
              <Grid item xs={6} sm={3}>
                <Box textAlign="center">
                  <Error color="error" sx={{ fontSize: 30 }} />
                  <Typography variant="h6">{stats.documentsByStatus.failed}</Typography>
                  <Typography variant="body2" color="textSecondary">Failed</Typography>
                </Box>
              </Grid>
            </Grid>
          </Paper>
        </Grid>
      </Grid>

      {/* Recent Documents and Environments */}
      <Grid container spacing={3}>
        <Grid item xs={12} md={6}>
          <Paper sx={{ p: 3, height: '100%' }}>
            <Typography variant="h6" gutterBottom>
              Recent Documents
            </Typography>
            {recentDocuments.length > 0 ? (
              <List>
                {recentDocuments.map((doc, index) => (
                  <React.Fragment key={doc.id}>
                    <ListItem>
                      <ListItemIcon>
                        {getStatusIcon(doc.status)}
                      </ListItemIcon>
                      <ListItemText
                        primary={doc.filename}
                        secondary={
                          <>
                            <Typography component="span" variant="caption" display="block">
                              {format(new Date(doc.created_at), 'MMM d, yyyy h:mm a')}
                            </Typography>
                            {doc.nodes_created !== undefined && (
                              <Typography component="span" variant="caption" color="textSecondary">
                                {doc.nodes_created} nodes, {doc.chunks_created} chunks
                              </Typography>
                            )}
                          </>
                        }
                      />
                      <Chip 
                        label={doc.status} 
                        size="small" 
                        color={getStatusColor(doc.status) as any}
                      />
                    </ListItem>
                    {index < recentDocuments.length - 1 && <Divider component="li" />}
                  </React.Fragment>
                ))}
              </List>
            ) : (
              <Typography color="textSecondary">
                No documents uploaded yet
              </Typography>
            )}
          </Paper>
        </Grid>

        <Grid item xs={12} md={6}>
          <Paper sx={{ p: 3, height: '100%' }}>
            <Typography variant="h6" gutterBottom>
              Environments
            </Typography>
            {environments.length > 0 ? (
              <List>
                {environments.map((env, index) => (
                  <React.Fragment key={env.id}>
                    <ListItem>
                      <ListItemIcon>
                        <Psychology color="primary" />
                      </ListItemIcon>
                      <ListItemText
                        primary={env.name}
                        secondary={env.description || 'No description'}
                      />
                    </ListItem>
                    {index < environments.length - 1 && <Divider component="li" />}
                  </React.Fragment>
                ))}
              </List>
            ) : (
              <Box textAlign="center" py={3}>
                <Typography color="textSecondary">
                  No environments created yet
                </Typography>
              </Box>
            )}
          </Paper>
        </Grid>
      </Grid>
    </Box>
  );
};

export default Dashboard;