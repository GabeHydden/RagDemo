import React, { useState, useEffect } from 'react';
import {
  Typography,
  Paper,
  Button,
  Box,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  IconButton,
  Chip,
  Dialog,
  DialogTitle,
  DialogContent,
  DialogActions,
  Select,
  MenuItem,
  FormControl,
  InputLabel,
  LinearProgress,
  Alert,
  CircularProgress,
} from '@mui/material';
import {
  Upload as UploadIcon,
  Delete as DeleteIcon,
  Visibility as ViewIcon,
  CloudUpload as CloudUploadIcon,
  ExpandMore as ExpandMoreIcon,
  ExpandLess as ExpandLessIcon,
} from '@mui/icons-material';
import api from '../config/api';

interface ProcessingProgress {
  total_chunks: number;
  processed_chunks: number;
  current_phase: string;
  start_time: string;
  processing_rate: number;
  estimated_completion_time?: string;
}

interface Document {
  id: string;
  filename: string;
  file_type: string;
  status: string;
  created_at: string;
  updated_at: string;
  environment_id?: string;
  chunks_created?: number;
  nodes_created?: number;
  edges_created?: number;
  error?: string;
  processing_progress?: ProcessingProgress;
}

interface Environment {
  id: string;
  name: string;
}

interface ProcessingLog {
  timestamp: string;
  type: string;
  message: string;
}

const Documents: React.FC = () => {
  const [documents, setDocuments] = useState<Document[]>([]);
  const [environments, setEnvironments] = useState<Environment[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [uploadDialogOpen, setUploadDialogOpen] = useState(false);
  const [selectedEnvironment, setSelectedEnvironment] = useState('');
  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const [expandedLogs, setExpandedLogs] = useState<{ [key: string]: boolean }>({});
  const [documentLogs, setDocumentLogs] = useState<{ [key: string]: ProcessingLog[] }>({});

  useEffect(() => {
    fetchDocuments();
    fetchEnvironments();
  }, []);

  useEffect(() => {
    // Set up periodic refresh for document status and logs
    const interval = setInterval(() => {
      const processingDocs = documents.filter(doc => doc.status === 'processing');
      
      if (processingDocs.length > 0) {
        fetchDocuments();
        
        processingDocs.forEach(doc => {
          if (expandedLogs[doc.id]) {
            fetchDocumentLogs(doc.id);
          }
        });
      }
    }, 2000);

    return () => clearInterval(interval);
  }, [documents, expandedLogs]);

  const fetchDocuments = async () => {
    try {
      setLoading(true);
      const response = await api.get('/api/v1/documents/');
      setDocuments(response.data);
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to fetch documents');
    } finally {
      setLoading(false);
    }
  };

  const fetchEnvironments = async () => {
    try {
      const response = await api.get('/api/v1/environments/');
      setEnvironments(response.data);
    } catch (err: any) {
      console.error('Failed to fetch environments:', err);
    }
  };

  const fetchDocumentLogs = async (documentId: string) => {
    try {
      const response = await api.get(`/api/v1/documents/${documentId}/logs`);
      setDocumentLogs(prev => ({
        ...prev,
        [documentId]: response.data.logs || []
      }));
    } catch (err: any) {
      console.error('Failed to fetch logs:', err);
    }
  };

  const toggleLogExpansion = async (documentId: string) => {
    const isExpanding = !expandedLogs[documentId];
    
    setExpandedLogs(prev => ({
      ...prev,
      [documentId]: isExpanding
    }));

    if (isExpanding && !documentLogs[documentId]) {
      await fetchDocumentLogs(documentId);
    }
  };

  const handleFileSelect = (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (file) {
      setUploadFile(file);
    }
  };

  const handleUpload = async () => {
    if (!uploadFile || !selectedEnvironment) return;

    try {
      setUploading(true);
      setError('');

      const formData = new FormData();
      formData.append('file', uploadFile);
      formData.append('environment_id', selectedEnvironment);

      await api.post('/api/v1/documents/upload', formData, {
        headers: {
          'Content-Type': 'multipart/form-data',
        },
      });

      setUploadDialogOpen(false);
      setUploadFile(null);
      setSelectedEnvironment('');
      fetchDocuments();
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to upload document');
    } finally {
      setUploading(false);
    }
  };

  const handleDelete = async (id: string) => {
    if (!window.confirm('Are you sure you want to delete this document?')) {
      return;
    }

    try {
      await api.delete(`/api/v1/documents/${id}`);
      fetchDocuments();
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to delete document');
    }
  };

  const formatPhase = (phase: string) => {
    const phaseMap: { [key: string]: string } = {
      'extracting_text': 'Extracting Text',
      'chunking': 'Creating Chunks',
      'extracting_entities': 'Extracting Entities',
      'completed': 'Completed',
      'failed': 'Failed',
    };
    return phaseMap[phase] || phase;
  };

  const getLogTypeColor = (type: string) => {
    switch (type) {
      case 'error':
        return '#f44336';
      case 'warning':
        return '#ff9800';
      case 'success':
        return '#4caf50';
      default:
        return '#2196f3';
    }
  };

  const getStatusChip = (status: string) => {
    const statusColors: { [key: string]: 'default' | 'primary' | 'success' | 'error' | 'warning' } = {
      pending: 'default',
      processing: 'primary',
      processed: 'success',
      failed: 'error',
    };

    return (
      <Chip
        label={status}
        color={statusColors[status] || 'default'}
        size="small"
      />
    );
  };

  const handleDialogClose = () => {
    setUploadDialogOpen(false);
    setUploadFile(null);
    setSelectedEnvironment('');
    setError('');
  };

  if (loading) {
    return (
      <Box display="flex" justifyContent="center" mt={4}>
        <CircularProgress />
      </Box>
    );
  }
  return (
    <div>
      <Box display="flex" justifyContent="space-between" alignItems="center" mb={3}>
        <Typography variant="h4">Documents</Typography>
        <Button
          variant="contained"
          startIcon={<UploadIcon />}
          onClick={() => setUploadDialogOpen(true)}
        >
          Upload Document
        </Button>
      </Box>

      {error && (
        <Alert severity="error" sx={{ mb: 2 }} onClose={() => setError('')}>
          {error}
        </Alert>
      )}

      {documents.length === 0 ? (
        <Paper sx={{ p: 3 }}>
          <Typography color="textSecondary">
            No documents uploaded yet. Click "Upload Document" to get started.
          </Typography>
        </Paper>
      ) : (
        <TableContainer component={Paper}>
          <Table>
            <TableHead>
              <TableRow>
                <TableCell>Filename</TableCell>
                <TableCell>Type</TableCell>
                <TableCell>Environment</TableCell>
                <TableCell>Status</TableCell>
                <TableCell>Processing Info</TableCell>
                <TableCell>Uploaded</TableCell>
                <TableCell>Actions</TableCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {documents.map((doc) => (
                <React.Fragment key={doc.id}>
                  <TableRow>
                    <TableCell>{doc.filename}</TableCell>
                    <TableCell>{doc.file_type.toUpperCase()}</TableCell>
                    <TableCell>
                      {environments.find((e) => e.id === doc.environment_id)?.name || '-'}
                    </TableCell>
                    <TableCell>{getStatusChip(doc.status)}</TableCell>
                    <TableCell>
                    {doc.status === 'processed' && (
                      <Typography variant="caption">
                        Chunks: {doc.chunks_created || 0}, 
                        Nodes: {doc.nodes_created || 0}, 
                        Edges: {doc.edges_created || 0}
                      </Typography>
                    )}
                    {doc.status === 'failed' && (
                      <Typography variant="caption" color="error">
                        {doc.error || 'Processing failed'}
                      </Typography>
                    )}
                    {doc.status === 'processing' && doc.processing_progress && (
                      <Box>
                        <Typography variant="caption" display="block">
                          Phase: {formatPhase(doc.processing_progress.current_phase)}
                        </Typography>
                        <Typography variant="caption" display="block">
                          Chunks: {doc.processing_progress.processed_chunks}/{doc.processing_progress.total_chunks}
                          {doc.processing_progress.total_chunks > 0 && 
                            ` (${doc.processing_progress.total_chunks - doc.processing_progress.processed_chunks} remaining)`
                          }
                        </Typography>
                        {doc.processing_progress.total_chunks > 0 && (
                          <>
                            <LinearProgress 
                              variant="determinate" 
                              value={(doc.processing_progress.processed_chunks / doc.processing_progress.total_chunks) * 100}
                              sx={{ width: 150, mt: 1 }} 
                            />
                            <Typography variant="caption" display="block">
                              Rate: {doc.processing_progress.processing_rate.toFixed(1)} chunks/s
                            </Typography>
                            {doc.processing_progress.estimated_completion_time && (
                              <Typography variant="caption" display="block">
                                ETA: {new Date(doc.processing_progress.estimated_completion_time).toLocaleTimeString()}
                              </Typography>
                            )}
                          </>
                        )}
                      </Box>
                    )}
                    {doc.status === 'processing' && !doc.processing_progress && (
                      <LinearProgress sx={{ width: 100 }} />
                    )}
                  </TableCell>
                  <TableCell>
                    {new Date(doc.created_at).toLocaleDateString()}
                  </TableCell>
                    <TableCell>
                      {(doc.status === 'processing' || documentLogs[doc.id]) && (
                        <IconButton
                          size="small"
                          onClick={() => toggleLogExpansion(doc.id)}
                          title={expandedLogs[doc.id] ? 'Hide logs' : 'Show logs'}
                        >
                          {expandedLogs[doc.id] ? <ExpandLessIcon /> : <ExpandMoreIcon />}
                        </IconButton>
                      )}
                      <IconButton
                        size="small"
                        onClick={() => handleDelete(doc.id)}
                        title="Delete"
                      >
                        <DeleteIcon />
                      </IconButton>
                    </TableCell>
                  </TableRow>
                  {expandedLogs[doc.id] && (
                    <TableRow>
                      <TableCell colSpan={7} sx={{ backgroundColor: '#f5f5f5', p: 2 }}>
                        <Typography variant="subtitle2" sx={{ mb: 1, fontWeight: 'bold' }}>
                          Processing Logs
                        </Typography>
                        <Box sx={{ 
                          maxHeight: 400, 
                          overflowY: 'auto',
                          backgroundColor: '#1e1e1e',
                          color: '#d4d4d4',
                          p: 2,
                          borderRadius: 1,
                          fontFamily: 'monospace',
                          fontSize: '0.85rem'
                        }}>
                          {documentLogs[doc.id] && documentLogs[doc.id].length > 0 ? (
                            documentLogs[doc.id].map((log, idx) => (
                              <Box key={idx} sx={{ mb: 1, whiteSpace: 'pre-wrap', wordBreak: 'break-word' }}>
                                <span style={{ color: '#888' }}>
                                  [{new Date(log.timestamp).toLocaleTimeString()}]
                                </span>
                                {' '}
                                <span style={{ color: getLogTypeColor(log.type) }}>
                                  {log.type.toUpperCase()}:
                                </span>
                                {' '}
                                <span>{log.message}</span>
                              </Box>
                            ))
                          ) : (
                            <Typography variant="body2" sx={{ color: '#888' }}>
                              No logs available yet...
                            </Typography>
                          )}
                        </Box>
                      </TableCell>
                    </TableRow>
                  )}
                </React.Fragment>
              ))}
            </TableBody>
          </Table>
        </TableContainer>
      )}

      {/* Upload Dialog */}
      <Dialog
        open={uploadDialogOpen}
        onClose={handleDialogClose}
        maxWidth="sm"
        fullWidth
      >
        <DialogTitle>Upload Document</DialogTitle>
        <DialogContent>
          <Box sx={{ mt: 2 }}>
            <FormControl fullWidth sx={{ mb: 2 }} required>
              <InputLabel>Environment *</InputLabel>
              <Select
                value={selectedEnvironment}
                label="Environment *"
                onChange={(e) => setSelectedEnvironment(e.target.value)}
                required
              >
                {environments.map((env) => (
                  <MenuItem key={env.id} value={env.id}>
                    {env.name}
                  </MenuItem>
                ))}
              </Select>
            </FormControl>
            
            {environments.length === 0 && (
              <Alert severity="warning" sx={{ mb: 2 }}>
                Please create an environment first before uploading documents.
              </Alert>
            )}

            <Button
              variant="outlined"
              component="label"
              fullWidth
              startIcon={<CloudUploadIcon />}
              sx={{ mb: 2 }}
            >
              {uploadFile ? uploadFile.name : 'Choose File'}
              <input
                type="file"
                hidden
                accept=".pdf,.docx,.txt,.md,.html,.rtf"
                onChange={handleFileSelect}
              />
            </Button>

            {uploadFile && (
              <Typography variant="body2" color="textSecondary">
                File size: {(uploadFile.size / 1024 / 1024).toFixed(2)} MB
              </Typography>
            )}
          </Box>
        </DialogContent>
        <DialogActions>
          <Button onClick={handleDialogClose} disabled={uploading}>
            Cancel
          </Button>
          <Button
            onClick={handleUpload}
            variant="contained"
            disabled={!uploadFile || !selectedEnvironment || uploading}
            startIcon={uploading ? <CircularProgress size={20} /> : null}
          >
            {uploading ? 'Uploading...' : 'Upload'}
          </Button>
        </DialogActions>
      </Dialog>
    </div>
  );
};

export default Documents;